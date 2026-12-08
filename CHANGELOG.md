# Cambios de Top Iris

## 1.2.1~beta2
- Cada enlace va por separado con el nombre de su fuente delante: [Telegram], [Torrentio] o [Peerflix]. Ya no se juntan.
- Quitada la línea de abajo de la ficha de enlaces (la que decía «Torrentio + Peerflix: …»).
- Cada página de películas y series trae al menos 200 pósters con enlaces. La primera vez tarda (sale una barra de progreso); después se recuerda 24 h. Las listas principales se preparan solas en segundo plano.
- Al abrir Top Iris siempre se entra por el menú principal, aunque la última vez salieras desde dentro de Películas.
- Series: los capítulos vistos salen marcados (visto / a medias con su %), las temporadas dicen «N de M vistos», y con el menú contextual se puede «Marcar como visto / no visto».
- Telegram ya no se consulta en la comprobación masiva de listas (frenaba la cuenta); se busca al entrar en cada título.
- Si Peerflix está saturado («demasiadas peticiones»), se espera y se reintenta en vez de perder sus enlaces.

## 1.2.1~beta1
- Ficha nueva al entrar en una película o episodio: enlaces a la izquierda y póster, datos y sinopsis a la derecha (la sinopsis ya no es una línea de la lista).
- Las listas (populares, géneros, búsquedas…) solo muestran títulos con enlaces de Torrentio, Peerflix o Telegram. Se puede desactivar en Ajustes → Fuentes.
- Si un título no tiene enlaces, no se abre la ficha: sale un aviso.
- Arreglo: al parar un vídeo nada más reanudarlo ya no se pierde el punto donde ibas.
- Canal Beta (`repository.topiris.beta`) para el equipo de pruebas; el canal Estable solo recibe versiones publicadas.

## 1.2.0
- Repositorio Kodi propio (`repository.topiris`): Kodi actualiza Top Iris automáticamente.
- Telegram: la calidad se saca de la resolución real del vídeo cuando el nombre del archivo no la dice.

## 1.1.0
- Seguir viendo: la reproducción continúa donde se quedó (películas y episodios), con menú «Seguir viendo».
- Ajuste de reanudación: preguntar, continuar siempre o empezar siempre desde el principio.
- Solo calidades 4K, 1080p y 720p (cada una se puede desactivar en Ajustes → Fuentes).

## 1.0.0
- Primera versión: TMDB (pósters y sinopsis), Torrentio y Peerflix con Elementum, Telegram,
  solo fuentes con peers, pulsación larga para añadir a Favoritos de Kodi.
