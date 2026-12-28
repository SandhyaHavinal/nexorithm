document.addEventListener('DOMContentLoaded',()=>{
 const all=document.getElementById('select-all');
 if(all) all.addEventListener('change',()=>document.querySelectorAll('.paper-check').forEach(x=>x.checked=all.checked));
 document.querySelectorAll('.drop input').forEach(i=>i.addEventListener('change',()=>{let b=i.closest('.drop').querySelector('b');b.textContent=i.files.length?`${i.files.length} PDF file(s) selected`:'Choose multiple PDF files'}));
 document.querySelectorAll('form').forEach(f=>f.addEventListener('submit',()=>{let b=f.querySelector('button[type=submit],button:not([type])');if(b){b.disabled=true;b.dataset.old=b.innerHTML;b.innerHTML='Working <span class="spinner"></span>'}}));
});