"use strict";
const form=document.getElementById("practice");
form.onsubmit=e=>e.preventDefault();
function update(){
 document.getElementById("summary").textContent=[form.querySelector('input[type="search"]').value||"All topics",
  form.querySelector("select").value,form.querySelector('input[type="checkbox"]').checked?"Compact":"Standard"].join(" · ");
}
form.oninput=update;form.onchange=update;
document.getElementById("move").onclick=()=>form.append(form.firstElementChild);
document.getElementById("clear").onclick=()=>{form.reset();update()};
update();
