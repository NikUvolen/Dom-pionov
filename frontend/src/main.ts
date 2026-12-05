import { createApp } from 'vue';
import { createPinia } from 'pinia';
import { createRouter, createWebHistory } from 'vue-router';
import App from './App.vue';
import Home from './views/Home.vue';
import './style.css';
import {useCart,persistCart} from './stores/cart';
const router = createRouter({ history:createWebHistory(), routes:[
 {path:'/',component:Home}, {path:'/catalog',component:()=>import('./views/Catalog.vue')},
 {path:'/favorites',component:()=>import('./views/Favorites.vue')},
 {path:'/constructor',component:()=>import('./views/Constructor.vue')}, {path:'/quiz',component:()=>import('./views/Quiz.vue')},
 {path:'/cart',component:()=>import('./views/Cart.vue')}, {path:'/login',component:()=>import('./views/Auth.vue')},
 {path:'/recover',component:()=>import('./views/Recovery.vue')}, {path:'/account',component:()=>import('./views/Account.vue')}, {path:'/admin/:section?',component:()=>import('./views/Admin.vue')},
] });
const pinia=createPinia();createApp(App).use(pinia).use(router).mount('#app');persistCart(useCart(pinia));
