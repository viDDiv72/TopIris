# Cambios de Iris

## 1.3.13
- Igual que 1.3.13~beta1.

## 1.3.13~beta1
- Fichas: si Peerflix (o Torrentio) se conecta pero no contesta, la primera ficha le espera como siempre y las siguientes, durante 10 minutos, solo 4 segundos. Los enlaces del otro servicio salen enseguida. En cuanto vuelve a contestar, se le espera como siempre.

## Listas de GitHub (26/12/2026, no cambia el add-on)
- El «no» de Torrentio se apunta 7 días: no se le vuelve a preguntar por lo mismo y esos títulos van directos a Peerflix.
- Si Torrentio no contesta en 10 minutos seguidos, o Peerflix en 20, la revisión deja de esperarles, publica y termina (antes se pasaba horas esperando).
- Tres revisiones al día en vez de una.

## 1.3.12
Publicada desde 1.3.12~beta1:
- Telegram: con un vídeo en marcha al actualizar Iris, Kodi aún podía tener que matarlo (el arreglo de la 1.3.11 no bastaba en Windows): ahora el vídeo se envía en trozos que miran si Iris se está parando, y las preguntas pendientes al motor de Telegram terminan al cerrarlo.
- Telegram: ya no se manda nada al motor después de cerrarlo (podía cerrar Kodi).
- Si empieza otro vídeo sin pararse el de Iris, Iris deja de apuntar su progreso en el capítulo.
- Al cerrarse Iris (actualización o salida de Kodi) se guarda por dónde vas.
- Telegram: se descartan tráilers y vídeos demasiado pequeños (menos de 300 MB en películas y de 40 MB en capítulos), y se entiende «Cap.205» (2x05) como en AllDebrid.

## 1.3.11
Publicada desde 1.3.11~beta1. Que una actualización de Iris no haga que Kodi tenga que matarlo (en Android eso puede cerrar Kodi):
- Telegram: con un vídeo en marcha, Iris corta la conexión al pararse y avisa «Iris se está actualizando: vuelve a abrir el vídeo». Antes Kodi lo mataba a los 5 segundos.
- Listas del menú: la bajada va por trozos y se para si Kodi lo pide; al encender Kodi ya no se bajan dos veces.
- Telegram: la descarga de reparación del motor también se para si Kodi lo pide.
- Siguiente capítulo: las preguntas a TMDB que hace Iris por detrás esperan como mucho 4 segundos (con 3 intentos) y no se repiten si Kodi está parando Iris.
- Torrents: si Iris se actualiza con un vídeo en marcha, el Iris nuevo sigue ese capítulo (por dónde vas, «visto» y siguiente capítulo).

## 1.3.10
Publicada desde 1.3.10~beta1:
- Telegram en Android: el motor que se descarga se comprueba con su huella antes de instalarlo, igual que en Windows.
- Telegram: el motor se guarda primero con otro nombre y se renombra al terminar; si aun así no carga, se descarga de nuevo (como mucho una vez por semana). Antes, un cierre de Kodi en ese momento dejaba Telegram roto.
- Imágenes de Iris comprimidas sin perder nada (mismos píxeles y mismos datos de color): el paquete baja de unos 17 a unos 13 MB.
- Listas diarias de GitHub (no es parte del add-on): lo que Torrentio no tiene se pregunta a Peerflix en una cola aparte y despacio. Antes Peerflix bloqueaba a GitHub y unos 4.000 títulos se quedaban «sin saber» para siempre.

## 1.3.9
Publicada desde 1.3.9~beta1:
- Con AllDebrid vinculado, los enlaces «sin peers» que salen al final de la lista tampoco enseñan los que dicen «latino» (se escapaban del filtro de la 1.3.8).

## 1.3.8
Publicada desde 1.3.8~beta1 y 1.3.8~beta2:
- Un servicio lento ya no se trata como cortado; el menú ya no espera a GitHub en cada vuelta y las fichas ya no esperan a TMDB si no contesta.
- Telegram: el vídeo ya no se guarda entero en el aparato, se avisa si no cabe, se borran los restos tras un cierre brusco y no se espera 90 segundos si no contesta.
- «No hay más capítulos por ahora» en series que siguen, en vez de «Serie finalizada».
- Limpieza de la caché de TMDB al arrancar.
- Ya no salen los enlaces en latino ni las copias antiguas que se hacían pasar por 1080p o 720p.
- Torrents de temporada entera: Elementum sabe qué archivo es el capítulo.

## 1.3.8~beta2
- Telegram: el vídeo ya no se guarda entero en el aparato mientras lo ves. Solo se baja un tramo de unos 300 MB por delante (antes, uno de 2 GB ocupaba 1,1 GB al minuto). Si no hay sitio para el vídeo, se avisa en vez de reproducirlo.
- Telegram: si Kodi se cerró de golpe viendo un vídeo, al volver a arrancar se borra lo que quedó.
- Telegram: si no contesta, ya no se hacen las demás búsquedas (antes, hasta 90 segundos de espera) y no se le busca en 10 minutos.
- Al acabar el último capítulo disponible de una serie que sigue, el aviso dice «No hay más capítulos por ahora: … continúa» en vez de «Serie finalizada».
- La caché de TMDB borra las copias de más de 7 días al arrancar Kodi.
- Ya no salen los enlaces cuyo nombre dice «latino» (sin decir también «castellano»).
- Las copias antiguas (XviD, .avi, BDrip, HDRip...) cuyo nombre no dice la resolución ya no salen como 1080p o 720p: son baja calidad y no se enseñan.
- Torrents de temporada entera: se le dice a Elementum qué archivo es el capítulo, para que no tenga que adivinarlo.

## 1.3.8~beta1
- Si Torrentio o AllDebrid conectan pero tardan en contestar, ya no se dan por cortados durante 10 minutos: Torrentio se reintenta una vez, como antes de la 1.3.5. Solo se dan por cortados si no se puede conectar (días de partido).
- Si GitHub no contesta, el menú principal ya no espera 6 segundos cada vez que vuelves a él: no se le pregunta otra vez en 10 minutos.
- Si TMDB no contesta, las fichas usan su copia guardada en 5 segundos como mucho (antes, 20 por consulta) y durante 10 minutos sin esperar.

## 1.3.7
Publicada desde 1.3.7~beta1:
- Ya no salen los torrents con menos de 3 peers cuando la misma fuente tiene otro enlace con más.

## 1.3.7~beta1
- Ya no salen los torrents con menos de 3 peers cuando la misma fuente tiene otro enlace con más: casi nunca arrancaban y Elementum tardaba un minuto en rendirse. Si una fuente solo tiene enlaces flojos, siguen saliendo. El orden no cambia.

## 1.3.6
Publicada desde 1.3.6~beta1:
- Series: si el 1x01 no tiene enlaces, se mira el último capítulo emitido y el primero de su temporada para decidir si salen en las listas.
- Telegram: con torrents ya listos, la lista no le espera más de 8 segundos.
- El proceso de fondo de Iris ya no se para si una parte falla, y siempre se cierra bien.

## 1.3.6~beta1
- Series: para salir en las listas ya no basta con mirar el 1x01. Si el 1x01 no tiene enlaces, se mira el último capítulo emitido y el primero de su temporada. Así vuelven series como Anatomía de Grey o Por trece razones. Las listas de GitHub se ponen al día en una semana.
- Telegram: si ya hay torrents, la lista no espera a Telegram más de 8 segundos (antes, hasta 90). Si tarda, sale un aviso y sus enlaces aparecen al volver a abrir el título.
- El proceso de fondo de Iris ya no se para si una parte falla, y siempre se cierra bien.

## 1.3.5
Publicada desde 1.3.5~beta1:
- Días de fútbol: si Torrentio no contesta, Iris lo nota en 5 segundos, deja de preguntarle 10 minutos y enseña los enlaces guardados de ese título, marcados como «guardado».
- Si AllDebrid no contesta, Iris sigue directamente con Elementum durante 10 minutos.
- AllDebrid: una respuesta rara al comprobar un enlace «sin peers» solo oculta ese enlace.

## 1.3.5~beta1
- Días de fútbol: si Torrentio no contesta (en España se corta los días de partido de LaLiga), Iris lo nota en 5 segundos en vez de esperar 24, deja de preguntarle 10 minutos y enseña los enlaces que guardó la última vez que abriste ese título, marcados como «guardado».
- Lo mismo con AllDebrid: si no contesta, Iris sigue directamente con Elementum durante 10 minutos.
- AllDebrid: si contesta algo raro al comprobar un enlace «sin peers», solo se oculta ese enlace; antes podía dejar la ficha sin ningún enlace.

## 1.3.4
Publicada desde las betas 1.3.4~beta1 y beta2:
- Al actualizarse Iris, su servicio se cierra entero. Antes se quedaba a medias y Kodi tenía que cerrarlo a la fuerza, lo que en Android podía cerrar Kodi.
- AllDebrid: los enlaces «sin peers · AllDebrid» solo salen si AllDebrid ya los tiene.

## 1.3.4~beta2
- AllDebrid: los enlaces «sin peers · AllDebrid» solo salen si AllDebrid ya los tiene. Antes salían siempre y, si no los tenía, fallaban al pulsarlos.

## 1.3.4~beta1
- Al actualizarse Iris, su servicio se cierra entero. Antes se quedaba a medias y Kodi tenía que cerrarlo a la fuerza, lo que en Android podía cerrar Kodi.

## 1.3.3
Publicada desde 1.3.3~beta1:
- Telegram: renovación y recuperación más seguras de la copia de la sesión, incluso si el dispositivo se apaga durante el cambio.
- Telegram: las descargas temporales quedan protegidas frente a limpiezas simultáneas entre hilos.
- Series: las novedades que ya están disponibles en plataformas de España aparecen primero, sin incluir fechas futuras; el resto continúa por popularidad.

## 1.3.3~beta1
- Telegram: al renovar la copia de la sesión, la copia anterior se conserva hasta que la nueva está completa. Si el dispositivo se apaga durante el cambio, Iris recupera la copia válida al arrancar.
- Telegram: la limpieza de vídeos temporales queda protegida entre hilos para no olvidar una descarga que empiece al mismo tiempo.
- Series: las novedades que ya están disponibles en plataformas de España aparecen primero, ordenadas de más nueva a más antigua. Las fechas futuras no cuentan y el resto del catálogo continúa después por popularidad.

## 1.3.2
- Android: cierre más seguro de Telegram/TDLib al arrancar, actualizar o cerrar Kodi. Iris espera a que terminen sus hilos antes de liberar la librería nativa.
- La copia de seguridad de Telegram se hace después de parar TDLib y guarda solo la sesión. Ya no duplica la caché de vídeos descargados.
- Si TDLib no termina de cerrar, Iris conserva la sesión y no destruye un cliente que todavía esté en uso.

## 1.3.1
Publicada desde las betas 1.3.1~beta1 a beta3:
- Películas: ponen «(vista)» o «(a medias · quedan 35 min)».
- Capítulos: los que están a medias dicen cuántos minutos quedan.
- Series: en las listas pone «vas por el 2x05», y al entrar en una empezada sale arriba «» Continuar: 2x06».
- Capítulos sin estrenar en gris, con su fecha.
- A falta de 1 minuto sale un aviso con «Ver ahora» y «Seguir viendo». Si no se toca, el siguiente se pone solo al terminar.
- La ventana que sale al parar en los créditos pone «Siguiente capítulo · serie 1x05 · elige enlace».
- Al parar un torrent, la lista de detrás ya no se queda vacía o a medias.
- Vistas: en aparatos lentos (Mibox) se ponen igual que en los demás, también al volver atrás.

## 1.3.1~beta3
- Al parar un torrent, la lista de detrás ya no se queda vacía o a medias: si le faltan filas, se vuelve a cargar sola en unos segundos.

## 1.3.1~beta2
- Películas: ponen «(vista)» o «(a medias · quedan 35 min)».
- Capítulos: los que están a medias dicen cuántos minutos quedan, en vez del porcentaje.
- Series: en las listas pone «vas por el 2x05».
- Al entrar en una serie empezada sale arriba «» Continuar: 2x06».
- Capítulos sin estrenar en gris, con su fecha. Al pulsarlos no se buscan enlaces.
- A falta de 1 minuto sale un aviso con «Ver ahora» y «Seguir viendo». Si no se toca, todo sigue como antes.

## 1.3.1~beta1
- Vistas: Iris espera a que la lista esté en pantalla antes de poner su vista, y comprueba que se ha puesto. En aparatos lentos (Mibox), sobre todo al volver atrás, la lista salía en muro. No cambia qué vista lleva cada pantalla.
- Series: la ventana que sale al terminar un capítulo pone «Siguiente capítulo · serie 1x05 · elige enlace».

## 1.3.0
Publicada desde las betas 1.3.0~beta1 a beta3:
- Buscar: encuentra los títulos por palabras sueltas, sin importar guiones, signos ni «2», «II» o «dos», y admite pequeñas erratas. También busca en TMDB lo que no está en la lista de Iris.
- Enlaces: si un enlace no arranca, vuelve la misma lista con ese enlace marcado «No arrancó» y el cursor en el siguiente. Si lo cancelas con Atrás, también vuelve.
- Enlaces: la lista de un título se recuerda 15 minutos, así al volver a entrar sale al momento.
- Torrents: si Elementum se cansa de esperar, se para y se borra esa descarga. Lo que ya tuvieras tú en Elementum no se toca.
- Series: al terminar un capítulo, el siguiente se reproduce solo. Si lo paras tú en los créditos, sale la lista de enlaces.
- Series → Por año y Por género: arriba pone «Series · …».

## 1.3.0~beta3
- Torrents: si Elementum se cansa de esperar (2 minutos) o lo cancelas, se para y se borra esa descarga, y vuelve la lista de enlaces. Antes seguía descargando aunque ya no se podía ver. Lo que ya tuvieras tú en Elementum no se toca.
- Series: al terminar un capítulo, el siguiente se reproduce solo, con el enlace más parecido al que estabas viendo (mismo torrent, fuente y calidad). Si no arranca, sale la lista. Si lo paras tú en los créditos, solo sale la lista, como antes.

## 1.3.0~beta2
- Enlaces: si cancelas con Atrás mientras un enlace está cargando, vuelve la lista en unos segundos, con el cursor en ese enlace y sin marcarlo (antes la lista no volvía).

## 1.3.0~beta1
- Buscar: encuentra los títulos por palabras sueltas. Ya no importan los guiones, los signos ni el orden, y «2», «II» y «dos» son lo mismo. Si no sale nada, admite pequeñas erratas.
- Buscar: los títulos que no están en la lista de Iris se buscan también en TMDB, y salen si tienen enlaces.
- Enlaces: si un enlace no arranca, vuelve la misma lista con ese enlace marcado «No arrancó» y el cursor en el siguiente. También al elegir el siguiente capítulo.
- Enlaces: la lista de un título se recuerda 15 minutos, así al volver a entrar sale al momento.
- Series → Por año y Por género: arriba pone «Series · …» (antes ponía «Películas · …»).

## 1.2.9
Publicada desde la beta 1.2.9~beta1:
- Películas → Por género: imagen propia para Suspense, Romance, Historia, Música y Película de TV.

## 1.2.9~beta1
- Películas → Por género: imagen propia para Suspense, Romance, Historia, Música y Película de TV (antes salía un círculo genérico).

## 1.2.8
Publicada desde las betas 1.2.8~beta1 y beta2:
- AllDebrid (opcional): se vincula en Ajustes → AllDebrid con un código en alldebrid.com/pin. Si AllDebrid tiene el torrent, se reproduce directo; si no, sigue con Elementum. Sin vincular, Iris funciona igual que antes.
- Iris continúa siempre donde lo dejaste, sin preguntar. Desaparece «Reproducción» de Ajustes.
- Lo ya visto conserva su marca aunque se vuelva a ver.

## 1.2.8~beta2
- Ajustes: desaparece «Reproducción». Iris continúa siempre donde lo dejaste, sin preguntar.
- Lo ya visto conserva su marca aunque se vuelva a ver (antes se perdía al pasar un minuto). Solo la quita «Marcar como no visto».

## 1.2.8~beta1
- AllDebrid (opcional): se vincula en Ajustes → AllDebrid con un código en alldebrid.com/pin, sin escribir claves. Sin vincular, Iris funciona igual que antes.
- Al elegir un torrent se pregunta primero a AllDebrid: si lo tiene, se reproduce directo; si no, sigue con Elementum.
- Con AllDebrid vinculado, los torrents sin peers salen al final de la lista, marcados «sin peers · AllDebrid».
- Reanudar, marcar como visto y pasar al siguiente capítulo funcionan también con los enlaces directos.

## 1.2.7
Publicada desde la beta 1.2.7~beta1: favoritos corregidos (películas, series y temporadas).

## 1.2.7~beta1
- Favoritos: las películas, series y temporadas guardadas con el menú de Kodi abren sus enlaces, temporadas o capítulos (antes volvían al menú principal). También sirve para los favoritos ya guardados.
- Al salir de la ficha de una película abierta desde Favoritos se vuelve a Favoritos.
- El menú contextual de una temporada ya no abre sus capítulos en segundo plano, y desaparece «Continuar viendo», que hacía lo mismo.

## 1.2.6
Publicada desde las betas 1.2.6~beta1 a beta5:
- Telegram: copia de seguridad de la sesión, que se restaura al arrancar sin pedir teléfono ni código. Ajustes muestra el estado de Telegram y solo ofrece conectar cuando no hay conexión.
- Series y películas a medias: copia de seguridad de los puntos de reanudación.
- Torrentio y Peerflix: un mismo torrent sale una sola vez.
- Favoritos: pulsación larga pregunta antes de añadir; las películas guardadas abren la ficha de enlaces; las series se pueden guardar por temporada.
- Pruebas automáticas del add-on (sin Kodi).

## 1.2.6~beta5
- Pulsación larga de OK en la ficha de enlaces: pregunta antes de añadir a Favoritos (ya no añade directamente).
- Favoritos de película: al abrirlos se muestra la ficha de enlaces para elegir el enlace (antes volvía al menú principal).
- Series: se puede añadir a Favoritos una temporada concreta (desde la lista de temporadas o desde la ficha de un episodio). Al abrirla salen sus capítulos.

## 1.2.6~beta4
- Torrentio y Peerflix: un mismo torrent (mismo infoHash) sale una sola vez, con los peers más altos y los proveedores que lo tenían.

## 1.2.6~beta3
- Ajustes → Telegram: «Conectar Telegram» solo aparece si no hay conexión; «Desconectar Telegram» solo aparece cuando está conectado.

## 1.2.6~beta2
- Ajustes → Telegram: nueva línea «Estado de Telegram» que muestra «Telegram activado», «Sesión guardada, sin conectar», «Conectando...» o el error. Se actualiza sola mientras el servicio está activo.

## 1.2.6~beta1
- Telegram: copia de seguridad de la sesión (`telegram_backup`). Si la sesión desaparece, se restaura al arrancar sin pedir teléfono ni código. Desconectar borra también la copia.
- Series y películas a medias: copia de seguridad de los puntos de reanudación (`resume_backup.json`). Si `resume.json` falta o está vacío, se usa la copia.
- Registro: se anota si la sesión de Telegram estaba, si había copia y si se restauró.

## 1.2.5
Publicada desde las betas 1.2.5~beta1 a beta4:
- Nuevo icono principal de Iris (perro con bobina).
- Películas y Series: «Por año» y «Por género» en Muro de iconos; dentro de un año o un género, Lista ampliada.
- «Todas» en Películas y en Series pasa a Lista. Estrenos y el resto de vistas en Lista ampliada.
- Las listas de catálogo, géneros, búsqueda, listas en vivo y «Seguir viendo» en Lista ampliada.

## 1.2.5~beta4
- «Todas» en Películas y en Series pasa a Lista (`VIEW_LIST`). Estrenos y el resto de vistas no cambian.

## 1.2.5~beta3
- «Por año» y «Por género» pasan a Muro de iconos (`VIEW_ICON_WALL`) en Películas y Series. El resto de vistas no cambia: Lista ampliada en catálogos, géneros, búsqueda, listas en vivo y «Seguir viendo»; Muro de información en episodios.

## 1.2.5~beta2
- Todas las secciones de Películas, Series y Estrenos pasan a Lista ampliada fija (`VIEW_BIG_LIST`): listas de catálogo, «Por año», «Por género», géneros, búsqueda, listas en vivo y «Seguir viendo». Los episodios no cambian (muro de información).

## 1.2.5~beta1
- Nuevo icono principal de Iris en Kodi (`iris_logo2.png`). El fanart y las imágenes internas no cambian.

## 1.2.4
Publicada desde las betas 1.2.3~beta5 a 1.2.3~beta22:
- Botón de ajustes del add-on corregido.
- «« Anterior» arriba y «Siguiente »» abajo, en películas, estrenos y series.
- Quitada la opción «Añadir a favoritos de Kodi» del menú de Iris (se mantiene la de Kodi).
- Orden de fuentes fijo: Torrentio, Peerflix, Telegram.
- Series y películas: carpetas «Por año» y «Por género» (géneros de TMDB).
- Imágenes propias por género (películas y series), y para Terror y Animación.
- Vistas: Por año (muro de iconos), dentro de un año (lista ampliada), Por género (muro de iconos), dentro de un género (lista ampliada).
- Encabezados: «Series · Nombre» en temporadas y capítulos; «Películas · valor» en películas por año o género.
- Nuevo icono principal de Iris (y de los repositorios, a 1.0.3).

## 1.2.3~beta22
- Encabezado: temporadas y capítulos muestran «Series · Nombre»; películas por año o género muestran «Películas · valor».

## 1.2.3~beta21
- Dentro de un año (películas y series) pasa a Lista ampliada. Por año y Por género siguen en Muro de iconos.

## 1.2.3~beta20
- Nuevo icono principal de Iris (perro con bobina de cine) en el add-on y en los dos repositorios. Repositorios a 1.0.3.

## 1.2.3~beta19
- La lista de años (Por año, películas y series) pasa a Muro de iconos.

## 1.2.3~beta18
- Imagen de terror: películas (género Terror) y series (género Misterio).

## 1.2.3~beta17
- Imágenes propias para las carpetas Por año y Por género de Películas y Series.

## 1.2.3~beta16
- Imágenes propias para cada género (películas y series) en la lista de géneros.

## 1.2.3~beta15
- Dentro de cada año (series y películas): Muro de iconos. Dentro de cada género: Lista ampliada.

## 1.2.3~beta14
- Dentro de cada año y de cada género (series y películas): Lista ampliada.

## 1.2.3~beta13
- Por género (carpeta de géneros) en Muro de iconos, como las listas de cada género.

## 1.2.3~beta12
- Prueba: dentro de año o género, Muro de iconos con contenido «files» (el skin solo muestra el muro con ese contenido).

## 1.2.3~beta11
- Dentro de un año o género: vista Lista ampliada (el Muro de iconos no se aplicaba en Kodi).

## 1.2.3~beta10
- Por año y Por género: vista Lista ampliada. Títulos dentro de un año o género: Muro de iconos. Arriba a la izquierda: Series, Películas, Estrenos, Por año, Por género (dentro: «Por año · 2026», «Por género · Drama»).

## 1.2.3~beta9
- Series y Películas: al entrar, carpetas «Todas», «Por año» y «Por género» (géneros de TMDB). Una serie o película con varios géneros sale en cada uno.

## 1.2.3
Publicada como estable. Incluye todo lo de las betas 1.2.3~beta1 a 1.2.3~beta8 (sin beta en el repositorio estable).

## 1.2.3~beta8
- Orden de fuentes: primero Torrentio, luego Peerflix y al final Telegram; dentro de cada uno, de más calidad a menos y por peers.

## 1.2.3~beta7
- Quitada la opción «Añadir a Favoritos de Kodi» del menú de mantener pulsado: queda la de Kodi «Añadir a favoritos».

## 1.2.3~beta6
- «« Anterior» va arriba de la lista y «Siguiente »» al final, en todas las listas paginadas.

## 1.2.3~beta5
- Arreglado: el botón de ajustes de Iris decía que el add-on no se podía configurar (formato de settings.xml).

## 1.2.3~beta4
- El botón atrás vuelve página a página: de la página 2 a la 1 y de la 1 al menú principal (las páginas se abren en su propia ventana).

## 1.2.3~beta3
- «« Anterior» y «Siguiente »» al final de cada lista: dos filas, sin icono de carpeta (la imagen es transparente; el texto lleva las flechas).

## 1.2.3~beta2
- Corregido: el menú principal no comprobaba las listas nuevas de GitHub (faltaba un import).
- Búsqueda de títulos y menú de Películas o Series en «Lista ampliada» (en «Lista» Kodi lo mostraba como muro).

## 1.2.3~beta1
- Ajustes: solo quedan Telegram (conectar y desconectar) y Reproducción.
- Vistas fijas: menú principal, temporadas y Buscar en «Lista ampliada»; películas, estrenos, series y búsquedas en «Lista»; episodios en «Muro de información».
- Quitado «Seguir viendo» del menú principal (la opción sigue en la ficha de cada título).
- Búsqueda sobre los títulos de la caché de GitHub: sin TMDB y sin contador de enlaces; solo pone «Buscando...».
- Al terminar un capítulo, Iris muestra el menú de fuentes del siguiente; al acabar la serie avisa «Serie finalizada».

## 1.2.2
Versión estable con lo probado en `1.2.2~beta1`:
- Al abrir Iris se comprueba si GitHub tiene listas nuevas; con Kodi encendido, el servicio también lo mira cada 30 minutos.
- La caché diaria ya no se queda bloqueada esperando a Peerflix: si se satura, descansa y continúa con Torrentio.
- Películas, estrenos y series se procesan por turnos y se publican avances cada 20 minutos.
- Archivos JSON más seguros, caché anterior de TMDB cuando falla internet y esperas acotadas al buscar fuentes.

## 1.2.2
Versión publicada:
- Icono principal y fanart nuevos (también en los repositorios, que pasan a la 1.0.2).
- Al abrir Iris se bajan en el momento las listas nuevas de GitHub.
- Caché de GitHub mucho más rápida (Peerflix ya no la frena) y las tres listas crecen a la vez.
- Mejoras de Codex: archivos guardados de forma más segura, copia de TMDB de respaldo y fichas sin esperas largas.

## 1.2.2~beta1
- Al abrir Iris se mira si GitHub tiene listas nuevas (un archivo pequeño, `info.json`) y, si las hay, se bajan en el momento. Antes se esperaba hasta 2 horas. Con Kodi encendido, el servicio también lo mira cada 30 minutos.
- Caché de GitHub mucho más rápida: Peerflix bloqueaba a GitHub y hacía esperar a todos (de 5 min a 43 min por cada 200 títulos). Ahora, si Peerflix se satura, descansa 10 minutos y esos títulos se repasan al día siguiente; con Torrentio se sigue teniendo paciencia.
- Películas, estrenos y series se comprueban por turnos, así las tres listas crecen a la vez. La lista se publica cada 20 minutos aunque vaya lenta.
- Incluye mejoras de Codex: los archivos se guardan de forma más segura, se usa la copia anterior de TMDB si falla internet y la ficha ya no espera hasta un minuto a un servidor.

## 1.2.1
Versión publicada con todo lo probado en las betas 1.2.1~beta1 a beta8:
- Ahora se llama **Iris**, con icono principal e iconos de sección nuevos.
- Menú principal: Películas, Estrenos, Series, Buscar película o serie y Seguir viendo. Los Ajustes están en la pulsación larga.
- Listas preparadas cada día en GitHub: solo títulos con enlaces, 200 pósters por página, flechas «Anterior» y «Siguiente» al final y sin esperas al pasar de página.
- Ficha propia: enlaces a la izquierda, póster, datos y sinopsis a la derecha.
- Enlaces separados por fuente (Telegram, Torrentio, Peerflix): 2 por calidad (4K, 1080p y 720p), los de más peers.
- Series: capítulos vistos y a medias marcados, y opción «Marcar como visto / no visto».
- Al abrir Iris siempre se entra por el menú principal; sin la carpeta «..» arriba de las listas.
- Arreglos de reanudación y de saturación de Torrentio y Peerflix.
## 1.2.1~beta8
- Fuera la carpeta «..» de arriba de las listas (se vuelve atrás con el mando). Es un ajuste general de Kodi («Mostrar elementos de carpeta superior»): Iris lo desactiva una sola vez en cada aparato; si se vuelve a activar en Kodi, no se toca más.

## 1.2.1~beta7
- Caché de GitHub con al menos 800 títulos (4 páginas) en Películas, Estrenos y Series, y publicación a medias cada 20 minutos mientras se carga.
- Al pasar de página ya no se comprueba nada en el momento: todo sale de GitHub, así Kodi no se queda «pensando». En la última página no hay «Siguiente».
- La ficha de una película espera menos cuando Peerflix está saturado (un solo reintento corto).
- Kodi mira cada 2 horas si GitHub tiene listas nuevas.
- Nuevo AGENT_SYNC.md para coordinar a varios agentes.

## 1.2.1~beta6
- Flecha «Anterior» (icono propio) junto a «Siguiente», al final de cada página: vuelve a la página anterior, una a una, hasta la primera. En la página 1 solo sale «Siguiente».
- Si Peerflix está saturado, se le deja descansar 10 minutos en vez de volver a preguntarle en cada bloque: las listas en vivo cargan bastante más rápido.
- Los títulos «sin enlaces» comprobados con Peerflix saturado se recuerdan 1 hora (antes se repetían en cada carga).

## 1.2.1~beta5
- Nueva flecha «Siguiente» (icono propio), siempre al final de la página, centrada y del tamaño de un póster.

## 1.2.1~beta4
- El icono principal nuevo ya se ve: el archivo se llama ahora `iris_icon.png` para que Kodi no siga usando la imagen antigua que tenía guardada.
- Todas las listas terminan con «Siguiente »». Al acabar la lista de GitHub, «Siguiente» sigue con más títulos con enlaces, sin repetir los ya mostrados.
- Caché de GitHub más paciente con Torrentio y Peerflix: va más despacio y, si la frenan, espera y reintenta.

## 1.2.1~beta3
- El add-on se llama ahora **Iris** (antes Top Iris), con icono principal e iconos de sección nuevos.
- Menú principal con solo cinco opciones: Películas, Estrenos, Series, Buscar película o serie y Seguir viendo. Los Ajustes están en la pulsación larga de cualquier opción.
- Caché en GitHub: cada día GitHub comprueba qué películas, estrenos y series tienen enlaces y lo guarda (rama `catalogo`). Iris solo descarga esa lista, así que las listas salen al momento. Es incremental: lo que tiene enlaces se recuerda siempre y cada día solo se miran los títulos nuevos.
- Enlaces: de cada fuente (Telegram, Torrentio, Peerflix) y cada calidad (4K, 1080p, 720p) quedan solo los 2 con más peers. Se ordenan por calidad. El número se puede cambiar en Ajustes → Fuentes.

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
