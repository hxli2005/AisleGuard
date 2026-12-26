//! Post-commit audit only. Replay slot indices in the original runner. No engine patches.
use serde_json::{json, Value};
use std::io;
use std::sync::{Arc, Mutex};
use waremax_config::DueTimeConfig;
use waremax_core::{RobotId, TaskId};
use waremax_metrics::EventTraceCollector;
use waremax_policies::{PolicyContext, TaskAllocationPolicy};
use waremax_sim::{create_policies, SimulationRunner};
use waremax_testing::{presets::ScenarioPreset, runner::build_world_from_config};

type Offer = (usize, f64, u32, Option<u32>, Option<u32>, Option<u32>);
#[derive(Default)]
struct Log {
    round: usize,
    offers: Vec<Offer>,
}

struct Replay {
    log: Arc<Mutex<Log>>,
    actions: Vec<Option<usize>>,
    base: Box<dyn TaskAllocationPolicy>,
}

impl TaskAllocationPolicy for Replay {
    fn name(&self) -> &'static str {
        "recorded_dispatch"
    }
    fn allocate(&self, ctx: &PolicyContext, id: TaskId) -> Option<RobotId> {
        let mut cars: Vec<_> = ctx
            .robots
            .values()
            .filter(|c| c.is_available())
            .map(|c| c.id)
            .collect();
        if cars.is_empty() {
            return None;
        }
        cars.sort_by_key(|c| c.0);
        let mut log = self.log.lock().unwrap();
        let base = self.base.allocate(ctx, id);
        let request = match self.actions.get(log.offers.len()) {
            Some(Some(i)) => Some(cars[*i]),
            _ => base,
        };
        let round = log.round;
        log.offers.push((
            round,
            ctx.current_time.as_seconds(),
            id.0,
            ctx.tasks[&id].order_id.map(|o| o.0),
            request.map(|c| c.0),
            base.map(|c| c.0),
        ));
        request
    }
}

fn main() {
    let args: Value = serde_json::from_reader(io::stdin()).unwrap();
    let mut config = ScenarioPreset::PeakHours.config();
    config.seed = args["seed"].as_u64().unwrap();
    config.simulation.duration_minutes = 12.;
    config.simulation.warmup_minutes = 0.;
    config.orders.due_times = Some(DueTimeConfig {
        due_type: "fixed".into(),
        minutes: 1.,
    });
    config.orders.arrival_process.rate_per_min = match args["scene"].as_str().unwrap() {
        "Peak" => 12.,
        "Tight" => 9.,
        _ => panic!("unknown scene"),
    };
    config.robots.count = 40;
    config.robots.speed_profile = Some(vec![0.5, 2.0]);
    config.policies.task_allocation.consider_busy = true;
    let mut world = build_world_from_config(&config);
    let log = Arc::new(Mutex::new(Log::default()));
    config.policies.task_allocation.alloc_type = args["base"].as_str().unwrap_or("auction").into();
    world.policies.task_allocation = Box::new(Replay {
        log: log.clone(),
        actions: serde_json::from_value(args["slots"].clone()).unwrap(),
        base: create_policies(&config.policies).task_allocation,
    });
    world.trace_collector = EventTraceCollector::new(1_000_000, 1.0);
    world.trace_collector.set_enabled(true);
    let mut sim = SimulationRunner::new(world, 12., 0.);
    sim.initialize();
    while !sim.is_finished() {
        if sim.next_is_dispatch() {
            log.lock().unwrap().round += 1;
        }
        if !sim.step() {
            break;
        }
    }
    let w = sim.world();
    let report = sim.report();
    let mut orders: Vec<_> = w.orders.values().collect();
    orders.sort_by_key(|o| o.id.0);
    let orders: Vec<_> = orders
        .iter()
        .map(|o| {
            let lines: Vec<_> = o.lines.iter().map(|l| (l.sku_id.0, l.quantity)).collect();
            (
                o.id.0,
                o.arrival_time.as_seconds(),
                o.due_time.unwrap().as_seconds(),
                lines,
                o.tasks_total,
                o.tasks_completed,
                o.completion_time.map(|t| t.as_seconds()),
            )
        })
        .collect();
    assert!(w.trace_collector.len() < 1_000_000);
    let events: Vec<_> = w
        .trace_collector
        .entries()
        .iter()
        .filter(|e| {
            matches!(
                e.event_type.as_str(),
                "TaskAssign" | "TaskComplete" | "OrderComplete"
            )
        })
        .collect();
    let mut tasks: Vec<_> = w
        .tasks
        .values()
        .map(|t| {
            (
                t.id.0,
                t.order_id.unwrap().0,
                t.source.access_node.0,
                t.destination_station.0,
                t.quantity,
            )
        })
        .collect();
    tasks.sort_by_key(|t| t.0);
    let mut nodes: Vec<_> = w.map.nodes.values().map(|n| (n.id.0, n.x, n.y)).collect();
    nodes.sort_by_key(|n| n.0);
    let log = log.lock().unwrap();
    println!(
        "{}",
        json!({"offers":log.offers,"orders":orders,"events":events,
        "nodes":nodes, "tasks":tasks, "end":report.duration_s, "completed": report.orders_completed,"late":report.orders_late})
    );
}
