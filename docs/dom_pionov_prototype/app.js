const APP_SCHEMA_VERSION = 5;

const DEFAULT_STATE = {
  schemaVersion: APP_SCHEMA_VERSION,
  flowers: [
    {id:1,name:'Сара Бернар',tone:'pink',image:'assets/peony-pink.jpg',price:350,bushes:35,ready:120,cut:72,reserved:18,available:54,stage:'Цветение',plot:'Участок A'},
    {id:2,name:'Дюшес де Немур',tone:'white',image:'assets/peony-white.jpg',price:390,bushes:20,ready:65,cut:41,reserved:11,available:30,stage:'Цветение',plot:'Участок B'},
    {id:3,name:'Корал Шарм',tone:'coral',image:'assets/peony-coral.jpg',price:430,bushes:18,ready:53,cut:39,reserved:8,available:31,stage:'Цветение',plot:'Участок C'},
    {id:4,name:'Ред Грейс',tone:'red',image:'assets/peony-red.jpg',price:470,bushes:14,ready:32,cut:28,reserved:7,available:21,stage:'Цветение',plot:'Участок D'}
  ],
  materials: [
    {id:1,name:'Плёнка прозрачная',category:'Упаковка',unit:'м',stock:84,min:20,pricePerUnit:12},
    {id:2,name:'Крафт-бумага',category:'Упаковка',unit:'м',stock:56,min:15,pricePerUnit:25},
    {id:3,name:'Лента атласная',category:'Лента',color:'Розовая',unit:'м',stock:31,min:10,pricePerUnit:18},
    {id:4,name:'Лента атласная',category:'Лента',color:'Белая',unit:'м',stock:24,min:10,pricePerUnit:17},
    {id:5,name:'Лента атласная',category:'Лента',color:'Бордовая',unit:'м',stock:18,min:8,pricePerUnit:22},
    {id:6,name:'Лента атласная',category:'Лента',color:'Зелёная',unit:'м',stock:14,min:8,pricePerUnit:20},
    {id:7,name:'Открытки',category:'Дополнение',unit:'шт.',stock:72,min:20,pricePerUnit:15},
    {id:8,name:'Шляпные коробки',category:'Упаковка',unit:'шт.',stock:12,min:5,pricePerUnit:180},
    {id:9,name:'Удобрение для пионов',category:'Уход',unit:'г',stock:3500,min:1000,pricePerUnit:0.18},
    {id:10,name:'Средство для обработки среза',category:'Уход',unit:'г',stock:1800,min:500,pricePerUnit:0.32},
    {id:11,name:'Флористические резинки',category:'Сборка',unit:'шт.',stock:120,min:30,pricePerUnit:2}
  ],
  clients: [
    {name:'Анна Котова',phone:'+7 999 555-42-18',ordersLifetime:8,spentLifetime:42600},
    {name:'Елена Мирова',phone:'+7 903 211-18-44',ordersLifetime:6,spentLifetime:36850},
    {name:'Максим Петров',phone:'+7 921 443-09-62',ordersLifetime:3,spentLifetime:14200},
    {name:'Ольга Ким',phone:'+7 985 631-22-10',ordersLifetime:2,spentLifetime:9900},
    {name:'Дарья Смирнова',phone:'+7 916 333-71-02',ordersLifetime:1,spentLifetime:4900},
    {name:'Ирина Волкова',phone:'+7 914 218-70-15',ordersLifetime:11,spentLifetime:68400}
  ],
  orders: [
    {id:1064,customer:'Анна Котова',phone:'+7 999 555-42-18',flowerId:1,flower:'Сара Бернар',qty:15,wrap:'Плёнка',ribbonColor:'Розовая',bouquetType:'Готовый',card:'С днём рождения!',delivery:'Доставка',address:'ул. Лесная, 8',date:'2026-09-15',time:'18:00',subtotal:6050,discountPct:5,discountAmount:303,sum:5747,status:'Новый',payment:'Оплачен',telegram:true},
    {id:1063,customer:'Максим Петров',phone:'+7 921 443-09-62',flowerId:2,flower:'Дюшес де Немур',qty:11,wrap:'Крафт',ribbonColor:'Белая',bouquetType:'Подобранный',card:'Спасибо!',delivery:'Самовывоз',address:'—',date:'2026-09-15',time:'17:00',subtotal:4790,discountPct:3,discountAmount:144,sum:4646,status:'Собирается',payment:'Оплачен',telegram:true},
    {id:1062,customer:'Елена Мирова',phone:'+7 903 211-18-44',flowerId:3,flower:'Корал Шарм',qty:17,wrap:'Крафт',ribbonColor:'Бордовая',bouquetType:'Готовый',card:'',delivery:'Доставка',address:'пр. Мира, 24',date:'2026-09-15',time:'19:30',subtotal:8110,discountPct:5,discountAmount:406,sum:7704,status:'Доставка',payment:'Оплачен',telegram:false},

    {id:1061,customer:'Ирина Волкова',phone:'+7 914 218-70-15',flowerId:1,flower:'Сара Бернар',qty:21,wrap:'Плёнка',ribbonColor:'Белая',bouquetType:'Подобранный',card:'',delivery:'Доставка',address:'ул. Байкальская, 31',date:'2026-09-14',time:'16:00',subtotal:8150,discountPct:7,discountAmount:571,sum:7579,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1060,customer:'Анна Котова',phone:'+7 999 555-42-18',flowerId:3,flower:'Корал Шарм',qty:15,wrap:'Крафт',ribbonColor:'Бордовая',bouquetType:'Готовый',card:'Поздравляю!',delivery:'Доставка',address:'ул. Лесная, 8',date:'2026-09-13',time:'14:00',subtotal:7250,discountPct:5,discountAmount:363,sum:6887,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1059,customer:'Ольга Ким',phone:'+7 985 631-22-10',flowerId:2,flower:'Дюшес де Немур',qty:9,wrap:'Плёнка',ribbonColor:'Зелёная',bouquetType:'Подобранный',card:'',delivery:'Самовывоз',address:'—',date:'2026-09-12',time:'12:00',subtotal:3810,discountPct:0,discountAmount:0,sum:3810,status:'Выполнен',payment:'Оплачен',telegram:false},
    {id:1058,customer:'Елена Мирова',phone:'+7 903 211-18-44',flowerId:1,flower:'Сара Бернар',qty:15,wrap:'Крафт',ribbonColor:'Розовая',bouquetType:'Готовый',card:'Для мамы',delivery:'Доставка',address:'пр. Мира, 24',date:'2026-09-11',time:'18:00',subtotal:6050,discountPct:5,discountAmount:303,sum:5747,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1057,customer:'Дарья Смирнова',phone:'+7 916 333-71-02',flowerId:4,flower:'Ред Грейс',qty:11,wrap:'Плёнка',ribbonColor:'Бордовая',bouquetType:'Подобранный',card:'',delivery:'Доставка',address:'ул. Карла Маркса, 9',date:'2026-09-10',time:'19:00',subtotal:5970,discountPct:0,discountAmount:0,sum:5970,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1056,customer:'Ирина Волкова',phone:'+7 914 218-70-15',flowerId:3,flower:'Корал Шарм',qty:19,wrap:'Крафт',ribbonColor:'Белая',bouquetType:'Готовый',card:'',delivery:'Самовывоз',address:'—',date:'2026-09-09',time:'15:00',subtotal:8470,discountPct:7,discountAmount:593,sum:7877,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1055,customer:'Максим Петров',phone:'+7 921 443-09-62',flowerId:1,flower:'Сара Бернар',qty:9,wrap:'Плёнка',ribbonColor:'Зелёная',bouquetType:'Готовый',card:'Спасибо!',delivery:'Доставка',address:'ул. Декабрьских Событий, 40',date:'2026-09-08',time:'20:00',subtotal:3950,discountPct:3,discountAmount:119,sum:3831,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1054,customer:'Анна Котова',phone:'+7 999 555-42-18',flowerId:2,flower:'Дюшес де Немур',qty:13,wrap:'Крафт',ribbonColor:'Белая',bouquetType:'Подобранный',card:'',delivery:'Доставка',address:'ул. Лесная, 8',date:'2026-09-07',time:'17:00',subtotal:5570,discountPct:5,discountAmount:279,sum:5291,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1053,customer:'Ольга Ким',phone:'+7 985 631-22-10',flowerId:1,flower:'Сара Бернар',qty:11,wrap:'Плёнка',ribbonColor:'Розовая',bouquetType:'Готовый',card:'',delivery:'Самовывоз',address:'—',date:'2026-09-06',time:'13:00',subtotal:4150,discountPct:0,discountAmount:0,sum:4150,status:'Выполнен',payment:'Оплачен',telegram:false},
    {id:1052,customer:'Елена Мирова',phone:'+7 903 211-18-44',flowerId:4,flower:'Ред Грейс',qty:15,wrap:'Крафт',ribbonColor:'Бордовая',bouquetType:'Подобранный',card:'С годовщиной!',delivery:'Доставка',address:'пр. Мира, 24',date:'2026-09-05',time:'18:30',subtotal:7850,discountPct:5,discountAmount:393,sum:7457,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1051,customer:'Ирина Волкова',phone:'+7 914 218-70-15',flowerId:1,flower:'Сара Бернар',qty:25,wrap:'Крафт',ribbonColor:'Розовая',bouquetType:'Готовый',card:'',delivery:'Доставка',address:'ул. Байкальская, 31',date:'2026-09-04',time:'16:30',subtotal:9750,discountPct:7,discountAmount:683,sum:9067,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1050,customer:'Анна Котова',phone:'+7 999 555-42-18',flowerId:3,flower:'Корал Шарм',qty:9,wrap:'Плёнка',ribbonColor:'Белая',bouquetType:'Подобранный',card:'',delivery:'Доставка',address:'ул. Лесная, 8',date:'2026-09-03',time:'12:00',subtotal:4370,discountPct:5,discountAmount:219,sum:4151,status:'Выполнен',payment:'Оплачен',telegram:true},
    {id:1049,customer:'Дарья Смирнова',phone:'+7 916 333-71-02',flowerId:2,flower:'Дюшес де Немур',qty:15,wrap:'Крафт',ribbonColor:'Зелёная',bouquetType:'Готовый',card:'',delivery:'Самовывоз',address:'—',date:'2026-09-02',time:'15:00',subtotal:6150,discountPct:0,discountAmount:0,sum:6150,status:'Выполнен',payment:'Оплачен',telegram:false},
    {id:1048,customer:'Максим Петров',phone:'+7 921 443-09-62',flowerId:3,flower:'Корал Шарм',qty:11,wrap:'Плёнка',ribbonColor:'Розовая',bouquetType:'Готовый',card:'',delivery:'Доставка',address:'ул. Декабрьских Событий, 40',date:'2026-09-01',time:'18:00',subtotal:5230,discountPct:3,discountAmount:157,sum:5073,status:'Выполнен',payment:'Оплачен',telegram:true}
  ],
  materialMovements: [
    {id:1,date:'2026-09-01',materialId:1,qty:120,type:'Начальный остаток',pricePerUnit:12,note:'Начальный остаток'},
    {id:2,date:'2026-09-01',materialId:3,qty:50,type:'Начальный остаток',pricePerUnit:18,note:'Начальный остаток'},
    {id:3,date:'2026-09-01',materialId:4,qty:45,type:'Начальный остаток',pricePerUnit:17,note:'Начальный остаток'},
    {id:4,date:'2026-09-01',materialId:5,qty:30,type:'Начальный остаток',pricePerUnit:22,note:'Начальный остаток'},
    {id:5,date:'2026-09-01',materialId:6,qty:25,type:'Начальный остаток',pricePerUnit:20,note:'Начальный остаток'},
    {id:6,date:'2026-09-01',materialId:2,qty:80,type:'Начальный остаток',pricePerUnit:25,note:'Начальный остаток'},
    {id:7,date:'2026-09-01',materialId:7,qty:100,type:'Начальный остаток',pricePerUnit:15,note:'Начальный остаток'},
    {id:8,date:'2026-09-01',materialId:9,qty:5000,type:'Начальный остаток',pricePerUnit:.18,note:'Начальный остаток'},
    {id:9,date:'2026-09-01',materialId:10,qty:2500,type:'Начальный остаток',pricePerUnit:.32,note:'Начальный остаток'},
    {id:10,date:'2026-09-03',materialId:1,qty:-7.2,type:'Расход',pricePerUnit:12,note:'Упаковка заказов'},
    {id:11,date:'2026-09-05',materialId:2,qty:-9.6,type:'Расход',pricePerUnit:25,note:'Упаковка заказов'},
    {id:12,date:'2026-09-07',materialId:3,qty:-8.4,type:'Расход',pricePerUnit:18,note:'Сборка букетов'},
    {id:13,date:'2026-09-08',materialId:4,qty:-6.0,type:'Расход',pricePerUnit:17,note:'Сборка букетов'},
    {id:14,date:'2026-09-10',materialId:5,qty:-5.4,type:'Расход',pricePerUnit:22,note:'Сборка букетов'},
    {id:15,date:'2026-09-11',materialId:9,qty:-900,type:'Расход',pricePerUnit:.18,note:'Уход за посадками'},
    {id:16,date:'2026-09-12',materialId:10,qty:-700,type:'Расход',pricePerUnit:.32,note:'Обработка среза'},
    {id:17,date:'2026-09-13',materialId:7,qty:-28,type:'Расход',pricePerUnit:15,note:'Открытки к заказам'},
    {id:18,date:'2026-09-14',materialId:1,qty:-8.8,type:'Расход',pricePerUnit:12,note:'Упаковка заказов'},
    {id:19,date:'2026-09-08',materialId:1,qty:30,type:'Поступление',pricePerUnit:12,note:'Поступление'},
    {id:20,date:'2026-09-09',materialId:3,qty:20,type:'Поступление',pricePerUnit:18,note:'Поступление'}
  ],
  telegramLog:[
    {time:'14:32',text:'Анне отправлено подтверждение заказа №1064'},
    {time:'14:33',text:'Новый заказ №1064 добавлен владельцу'},
    {time:'14:49',text:'Максиму отправлено сообщение: «Букет собирается»'},
    {time:'15:02',text:'Контроль остатков расходников выполнен'}
  ],
  selections:[
    {date:'2026-09-14',client:'Ирина Волкова',flower:'Сара Бернар',qty:21,budget:'8 000+ ₽',result:'Нежный розовый букет'},
    {date:'2026-09-12',client:'Ольга Ким',flower:'Дюшес де Немур',qty:9,budget:'4 000–6 000 ₽',result:'Светлый минималистичный букет'},
    {date:'2026-09-10',client:'Дарья Смирнова',flower:'Ред Грейс',qty:11,budget:'6 000–8 000 ₽',result:'Насыщенный торжественный букет'}
  ],
  plan:220000
};

function clone(v){return JSON.parse(JSON.stringify(v))}
function loadState(){
  let s=null;
  try{s=JSON.parse(localStorage.getItem('pionASState'))}catch(e){}
  if(!s || s.schemaVersion!==APP_SCHEMA_VERSION){s=clone(DEFAULT_STATE);saveState(s)}
  return s;
}
function saveState(s){localStorage.setItem('pionASState',JSON.stringify(s))}
function resetDemo(){localStorage.removeItem('pionASState');location.reload()}
function money(v){return Number(v||0).toLocaleString('ru-RU',{minimumFractionDigits:0,maximumFractionDigits:2})+' ₽'}
function qty(v){return Number(v||0).toLocaleString('ru-RU',{minimumFractionDigits:0,maximumFractionDigits:1})}
function toast(text){const t=document.getElementById('toast');if(!t)return;t.textContent=text;t.classList.add('show');clearTimeout(window.__toast);window.__toast=setTimeout(()=>t.classList.remove('show'),2300)}
function addTelegram(state,text){const d=new Date(),time=d.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'});state.telegramLog.unshift({time,text});state.telegramLog=state.telegramLog.slice(0,30)}
function formatDate(s){if(!s)return '—';return new Date(s+'T12:00:00').toLocaleDateString('ru-RU',{day:'2-digit',month:'2-digit',year:'numeric'})}
function todayISO(){return '2026-09-15'}
function getDiscountPct(state,phone){const c=state.clients.find(x=>x.phone===phone);const n=c?.ordersLifetime||0;return n>=10?7:n>=6?5:n>=3?3:0}
function ensureClient(state,name,phone){let c=state.clients.find(x=>x.phone===phone);if(!c){c={name,phone,ordersLifetime:0,spentLifetime:0};state.clients.push(c)}else if(name)c.name=name;return c}
function ribbonMaterial(state,color){return state.materials.find(m=>m.category==='Лента'&&m.color===color)}
function wrapUsage(state,order){
  const usage=[];
  if(order.wrap==='Плёнка')usage.push({materialId:1,qty:.8});
  if(order.wrap==='Крафт')usage.push({materialId:2,qty:1.2});
  if(order.wrap==='Коробка')usage.push({materialId:8,qty:1});
  const r=ribbonMaterial(state,order.ribbonColor);if(r)usage.push({materialId:r.id,qty:1.2});
  usage.push({materialId:11,qty:1});
  if(order.card)usage.push({materialId:7,qty:1});
  return usage;
}
function consumeMaterials(state,order){
  const usage=wrapUsage(state,order);order.materialUsage=usage;
  for(const u of usage){const m=state.materials.find(x=>x.id===u.materialId);if(!m)continue;m.stock=Math.max(0,m.stock-u.qty);state.materialMovements.push({id:Date.now()+Math.random(),date:order.date||todayISO(),materialId:m.id,qty:-u.qty,type:'Расход',pricePerUnit:m.pricePerUnit,note:`Заказ №${order.id}`})}
}
function reserveFlowers(state,order){const f=state.flowers.find(x=>x.id===order.flowerId);if(!f)return false;if(f.available<order.qty)return false;f.reserved+=order.qty;f.available=Math.max(0,f.cut-f.reserved);return true}
function restoreReservation(state,order){const f=state.flowers.find(x=>x.id===order.flowerId);if(!f)return;f.reserved=Math.max(0,f.reserved-order.qty);f.available=Math.max(0,f.cut-f.reserved)}
function completeFlowerMovement(state,order){const f=state.flowers.find(x=>x.id===order.flowerId);if(!f)return;f.reserved=Math.max(0,f.reserved-order.qty);f.cut=Math.max(0,f.cut-order.qty);f.available=Math.max(0,f.cut-f.reserved)}
function orderPrice(state,{flowerId,qty:stems,wrap='Плёнка',delivery='Доставка',phone=''}){
  const f=state.flowers.find(x=>x.id===Number(flowerId));
  const wrapCost=wrap==='Коробка'?900:wrap==='Крафт'?350:300;
  const deliveryCost=delivery==='Доставка' ? 500 : 0;
  const subtotal=(f?.price||0)*Number(stems||0)+wrapCost+deliveryCost;
  const discountPct=getDiscountPct(state,phone);const discountAmount=Math.round(subtotal*discountPct/100);
  return {subtotal,discountPct,discountAmount,sum:subtotal-discountAmount};
}
function createOrder(state,data){
  const id=Math.max(...state.orders.map(o=>o.id),1000)+1;
  const pricing=orderPrice(state,data);
  const flower=state.flowers.find(x=>x.id===Number(data.flowerId));
  const order={id,...data,flowerId:Number(data.flowerId),flower:flower?.name||'',qty:Number(data.qty),...pricing,status:data.status||'Новый',payment:data.payment||'Оплачен'};
  if(!reserveFlowers(state,order))return {ok:false,message:`Недостаточно стеблей. Доступно: ${flower?.available||0}`};
  consumeMaterials(state,order);ensureClient(state,order.customer,order.phone);state.orders.unshift(order);
  if(order.telegram)addTelegram(state,`Клиенту ${order.customer} отправлено подтверждение заказа №${id}`);
  addTelegram(state,`Новый заказ №${id}: ${order.flower}, ${order.qty} ст.`);
  return {ok:true,order};
}
function materialLabel(m){return m.category==='Лента'?`${m.name}, ${m.color.toLowerCase()}`:m.name}
