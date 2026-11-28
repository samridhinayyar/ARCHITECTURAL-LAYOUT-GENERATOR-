'use strict';
const form=document.getElementById('loginform'), msg=document.getElementById('message');
async function auth(mode){
 if(!form.reportValidity())return;
 const pw=document.getElementById('password');
 if(mode==='register'&&pw.value.length<12){msg.textContent='Choose at least 12 password characters.';return;}
 for(const b of form.querySelectorAll('button'))b.disabled=true;
 try{const r=await fetch('/api/auth/'+mode,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:document.getElementById('email').value,password:pw.value})});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Check your details.');if(mode==='login'){location.replace('/');return;}msg.textContent=d.message;pw.value='';}catch(e){msg.textContent=e.message;}finally{for(const b of form.querySelectorAll('button'))b.disabled=false;}
}
form.onsubmit=e=>{e.preventDefault();auth('login')};document.getElementById('register').onclick=()=>auth('register');
