'use strict';
const form=document.querySelector('#login');
form.addEventListener('submit',async event=>{
  event.preventDefault();
  const button=form.querySelector('button');
  const hint=form.querySelector('p');
  button.disabled=true;
  hint.textContent='';
  try{
    const response=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(Object.fromEntries(new FormData(form)))});
    form.elements.password.value='';
    if(response.ok){location.replace('/');return;}
    hint.textContent=response.status===429?'Слишком много попыток. Повторите через минуту.':
      response.status===503?'Служба аудита недоступна.':'Вход отклонён. Проверьте логин и пароль.';
  }catch{hint.textContent='Нет соединения с панелью.';}
  finally{button.disabled=false;}
});
