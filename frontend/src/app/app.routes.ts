import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./pages/home').then((m) => m.HomePage) },
  { path: 'module/:number', loadComponent: () => import('./pages/module').then((m) => m.ModulePage) },
  { path: 'watch/:id', loadComponent: () => import('./pages/player').then((m) => m.PlayerPage) },
  { path: 'search', loadComponent: () => import('./pages/search').then((m) => m.SearchPage) },
  { path: '**', redirectTo: '' },
];
