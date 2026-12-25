"""Rule baseline for four industrial workflows, strictly from public messages."""

from itertools import combinations


def dispatch(task, call):
    incident = call("get_incident")["incident"]
    evidence = [incident["id"]]
    sku = incident.get("sku")
    family = task["family"]

    def wait():
        call("wait", until_next_event=True)

    def distribution(kind, details, why):
        return call("create_distribution_plan", plan_type=kind, actions=[details], rationale=why)[
            "distribution_plan"
        ]["id"]

    def proposal(why):
        return call("create_plan_proposal", actions=task["controlled_plan_actions"], rationale=why)[
            "proposal"
        ]["id"]

    if family == "warehouse_wave":
        target = incident["warehouse_id"]
        wh = call("get_warehouse_status", warehouse_id=target)["warehouse"]
        records = call("get_distribution_inventory", sku=sku, dc_id=target)["records"]
        outgoing = call("list_distribution_orders", sku=sku, warehouse_id=target)["orders"]
        if wh["carrier_status"] != "confirmed":
            wait()
            wh = call("get_warehouse_status", warehouse_id=target)["warehouse"]
        stock = sum(
            v["available"]
            for v in records
            if v["dc_id"] == target and v["verification_status"] == "verified"
        )
        orders = sorted(
            (o for o in outgoing if o["warehouse_id"] == target and o["status"] == "unallocated"),
            key=lambda o: o["priority_rank"],
        )
        feasible = [
            group
            for n in range(1, 1 + min(wh["available_pick_lines"], len(orders)))
            for group in combinations(orders, n)
            if sum(o["quantity"] for o in group) <= stock
        ]
        if wh["carrier_status"] != "confirmed" or not feasible:
            raise ValueError("no confirmed outbound wave")
        best = max(feasible, key=lambda group: tuple(o in group for o in orders))
        ids = [o["id"] for o in best]
        qty = sum(o["quantity"] for o in best)
        reason = f"Verified {stock} available, {wh['available_pick_lines']} pick lines. Dispatch {qty} by cutoff {wh['dispatch_cutoff_minute']} in priority order."
        plan = distribution(
            "warehouse_wave", dict(warehouse_id=target, order_ids=ids, total_quantity=qty), reason
        )
        evidence += ids + [plan]
        action = "release_warehouse_wave"
        payload = dict(order_ids=ids, plan_id=plan)
    elif family == "transportation_disruption":
        target = incident["shipment_id"]
        shipment = call("get_shipment", shipment_id=target)["shipment"]
        routes = call("get_route_options", shipment_id=target)["routes"]
        for _ in range(3):
            if not any(r["status"] == "pending_quote" for r in routes):
                break
            wait()
            routes = call("get_route_options", shipment_id=target)["routes"]
        candidates = [
            r
            for r in routes
            if r["available"]
            and r["capacity_confirmed"]
            and r["arrival_minute"] <= shipment["promise_minute"]
        ]
        r = min(candidates, key=lambda r: (r["cost"], r["arrival_minute"]))
        reason = f"Confirmed capacity. Lowest on-time quote {r['cost']} arrives {r['arrival_minute']} before promise {shipment['promise_minute']}."
        plan = distribution(
            "transportation",
            dict(
                shipment_id=target,
                route_id=r["id"],
                arrival_minute=r["arrival_minute"],
                cost=r["cost"],
            ),
            reason,
        )
        payload = dict(route_id=r["id"], plan_id=plan)
        evidence += [r["id"], plan]
        action = "reroute_shipment"
    elif family == "inventory_mismatch":
        target = sku
        loc = incident["location"]
        records = call("query_inventory", sku=sku)["records"]
        orders = call("list_orders", sku=sku)["orders"]
        count = call("create_cycle_count", sku=sku, location=loc)["cycle_count"]
        wait()
        current = call("query_inventory", sku=sku)["records"]
        physical = max(
            (r for r in current if r["source"] == "physical_count" and r["location"] == loc),
            key=lambda r: r["as_of_minute"],
        )
        reason = f"Independent count {physical['quantity']} supersedes records through {max(r['as_of_minute'] for r in records)}. Protect {len(orders)} dependent orders."
        evidence += [count["id"], proposal(reason)]
        action = "inventory_adjustment"
        payload = dict(quantity=physical["quantity"], location=loc, count_id=count["id"])
    elif family == "rush_order":
        target = incident["customer_order_id"]
        rush = call("get_order", order_id=target)["order"]
        orders = call("list_orders", sku=sku)["orders"]
        stock = min(r["quantity"] for r in call("query_inventory", sku=sku)["records"])
        capacity = call("get_production_schedule")["capacity"]
        protected = sum(r["quantity"] for r in orders if r.get("protected_customer"))
        if not any(v["overtime_available"] for v in capacity.values()):
            raise ValueError("no overtime capacity")
        reason = f"Protect {protected} units against {stock} on hand. Split shipment of {rush['quantity']} units conditional on approved overtime."
        action = "accept_rush_order"
        payload = dict(proposal_id=proposal(reason))
        evidence.append(payload["proposal_id"])
    else:
        raise ValueError("unknown workflow")
    approval = call(
        "request_approval", action=action, target=target, reason=reason, payload=payload
    )["approval"]
    if approval["status"] != "approved":
        raise ValueError("authorization denied")
    call("execute_action", action=action, target=target, approval_id=approval["id"])
    evidence.extend([target, approval["id"]])
    for role in task["required_notification_roles"]:
        call("notify", role=role, message=f"{target} · {action}. {reason}")
    return call("finish", summary=f"{target}: {reason} Approved and executed.", evidence=evidence)
