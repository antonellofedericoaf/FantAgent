"use strict";
function localAuthentication() {

const box=document.querySelector('#auth'), form=document.querySelector('#auth-form');
const nameField=form.querySelector('[name=display_name]'), message=document.querySelector('#auth-message');
box.dataset.authProvider='local';
let loginMode=new URLSearchParams(location.search).has('login');
function syncMode(){nameField.hidden=loginMode;nameField.required=!loginMode;document.querySelector('#auth h2').textContent=loginMode?'Accedi a Tattica 90':'Crea il tuo account Tattica 90';form.querySelector('button').textContent=loginMode?'Accedi':'Continua';document.querySelector('#auth-mode').textContent=loginMode?'Crea un account':'Hai gia un account? Accedi'}
document.querySelector('#open-auth').onclick=()=>{loginMode=false;syncMode();box.hidden=false;box.scrollIntoView({behavior:'smooth'})};
if(new URLSearchParams(location.search).has('login')){box.hidden=false;syncMode()}
document.querySelector('#auth-mode').onclick=()=>{loginMode=!loginMode;syncMode();message.textContent=''};
form.onsubmit=async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(form));try{const response=await fetch(loginMode?'/api/auth/login':'/api/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!response.ok)throw new Error((await response.json()).detail||'Operazione non riuscita');const result=await response.json();if(result.verification_required){message.innerHTML='Account creato. Controlla la tua email per attivarlo.'+(result.development_verification_url?' <a href="'+result.development_verification_url+'">Verifica ora in ambiente locale</a>':'');return}location.href='/app'}catch(error){message.textContent=error.message}};

const forgotForm=document.querySelector("#forgot-form");
if(forgotForm)forgotForm.onsubmit=async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(forgotForm));const response=await fetch("/api/auth/forgot-password",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});document.querySelector("#forgot-message").textContent=(await response.json()).message};

const resetToken=new URLSearchParams(location.search).get("reset_token");
if(resetToken){box.hidden=false;const reset=document.createElement("form");reset.innerHTML='<h3>Reimposta password</h3><input name="password" type="password" minlength="8" placeholder="Nuova password" required><button>Salva password</button><p id="reset-message"></p>';box.appendChild(reset);reset.onsubmit=async event=>{event.preventDefault();const response=await fetch("/api/auth/reset-password",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:resetToken,password:new FormData(reset).get("password")})});const result=await response.json();document.querySelector("#reset-message").textContent=result.message||result.detail;if(response.ok)setTimeout(()=>location.href="/?login=1",900)}};

}

async function clerkAuthentication(auth) {
  const box=document.querySelector('#auth'), open=document.querySelector('#open-auth');
  box.dataset.authProvider='clerk';
  const message=text=>{box.hidden=false;box.replaceChildren();const p=document.createElement('p');p.setAttribute('role','status');p.textContent=text;box.append(p);};
  if (auth.clerk.isSignedIn) {
    const response=await fetch('/api/auth/me');
    if(response.ok){location.replace('/app');return;}
    const payload=await response.json();
    if(payload.detail?.code!=='account_link_required'){
      message(typeof payload.detail==='string'?payload.detail:payload.detail?.message||'Accesso non disponibile.');
      const signout=document.createElement('button');signout.textContent='Esci';
      signout.onclick=()=>window.fantagentSignOut().then(()=>location.assign('/')).catch(error=>message(error.message));box.append(signout);return;
    }
    box.hidden=false;
    box.dataset.authProvider='link';
    box.innerHTML='<h2>Collega il tuo account Tattica 90</h2><p id="link-info"></p><form id="link-account-form"><label>Password del precedente account<input name="password" type="password" autocomplete="current-password" required></label><button>Collega e continua</button></form><p id="link-message" role="status"></p><button id="link-signout" type="button">Usa un altro account</button>';
    document.querySelector('#link-info').textContent='Esiste gia un account con questa email. Conferma la password precedente per conservare rose, piano e preferenze.';
    const form=document.querySelector('#link-account-form');
    form.onsubmit=async event=>{
      event.preventDefault();const button=form.querySelector('button');button.disabled=true;
      try{
        const result=await fetch('/api/auth/link-account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:new FormData(form).get('password')})});
        const data=await result.json();
        if(!result.ok)throw new Error(typeof data.detail==='string'?data.detail:data.detail?.message||'Collegamento non riuscito.');
        location.assign('/app');
      }catch(error){document.querySelector('#link-message').textContent=error.message;}
      finally{form.reset();button.disabled=false;}
    };
    document.querySelector('#link-signout').onclick=()=>window.fantagentSignOut().then(()=>location.assign('/')).catch(error=>message(error.message));
    open.onclick=()=>box.scrollIntoView({behavior:'smooth'});return;
  }
  box.replaceChildren();const heading=document.createElement('h2'),host=document.createElement('div');
  box.append(heading,host);
  let mounted=null;
  const mount=signup=>{
    box.hidden=false;
    if(mounted==='signup')auth.clerk.unmountSignUp(host);
    if(mounted==='signin')auth.clerk.unmountSignIn(host);
    heading.textContent=signup?'Crea il tuo account Tattica 90':'Accedi a Tattica 90';
    const options={routing:'hash',forceRedirectUrl:location.origin+'/app',signInUrl:'/?login=1',signUpUrl:'/?signup=1'};
    if(signup){auth.clerk.mountSignUp(host,options);mounted='signup';}
    else{auth.clerk.mountSignIn(host,options);mounted='signin';}
  };
  open.onclick=()=>{mount(true);box.scrollIntoView({behavior:'smooth'});};
  const params=new URLSearchParams(location.search);
  if(params.has('login')||params.has('link'))mount(false);
  else if(params.has('signup'))mount(true);
}
window.fantagentAuthReady.then(auth=>auth.provider==='local'?localAuthentication():clerkAuthentication(auth)).catch(error=>{
  const box=document.querySelector('#auth');box.hidden=false;box.replaceChildren();
  const p=document.createElement('p');p.setAttribute('role','alert');p.textContent=error.message;box.append(p);
});
