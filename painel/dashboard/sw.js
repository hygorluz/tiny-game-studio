// service worker só das notificações do painel. Com ele as notificações são "persistentes": qualquer
// carga da página lista as que estão no sistema (registration.getNotifications) e fecha as de alertas já
// resolvidos, mesmo depois de recarregar, de o Chrome descartar a aba ou de outra aba tê-las criado.
// Não intercepta fetch nem guarda cache.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil((async () => {
    const abas = await self.clients.matchAll({type: 'window', includeUncontrolled: true});
    const aba = abas.find(c => new URL(c.url).origin === self.location.origin);
    if (!aba) return self.clients.openWindow('/#alertas');
    aba.postMessage({abrir: 'alertas'});
    return aba.focus();
  })());
});
