let result,i=0
function show(){
 let row=result.trace[i]
 summary.textContent='t='+row.state.t+' / '+deadline.value+'  离线规则 · '+(row.action||row.state.terminal)
 document.querySelector('pre').textContent=JSON.stringify(row.action?row.state:result.reference,null,2)
 next.disabled=!row.action
}
async function start(){
 result=await (await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({deadline:deadline.value,fee:fee.value,bits:bits.value})})).json()
 i=0;show()
}
document.onchange=start
next.onclick=()=>{i++;show()}
reset.onclick=()=>{i=0;show()}
start()
