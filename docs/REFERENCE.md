# Referencia de integraciones de Isla

Isla también puede detectar actividad de Codex desde los metadatos locales de sus archivos de sesión cuando el hook todavía no emitió eventos. Puede conservar el último mensaje del usuario para la vista previa. Esta detección se puede desactivar en Configuración → Detectar sesiones locales de Codex. Los permisos urgentes requieren el hook de Codex revisado y confiado. El formato local puede cambiar con las versiones de Codex.

Cuando Windows no entrega la carátula, Isla puede buscarla en la API pública de iTunes. Envía título y artista a Apple y acepta únicamente coincidencias de ambos. La imagen puede corresponder a otra edición del mismo tema. Desactivá esta consulta en Configuración → Buscar portadas en internet. Las imágenes se guardan localmente en una caché limitada.

## Favoritos de Spotify

Para mostrar el corazón real, creá una app en [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), registrá `http://127.0.0.1:8765/callback` como redirect URI y elegí Spotify Favoritos en Configuración. Ingresá el Client ID y autorizá en el navegador. Se solicitan permisos para leer la canción actual y leer/modificar la biblioteca. El corazón verde indica una canción guardada y se puede pulsar para cambiar su estado. La autorización queda en memoria hasta cerrar Isla. Si no hay coincidencia con la sesión local o la API no permite acceso, el corazón se oculta.

## Google Calendar y Meet

Desde Configuración elegí Google Meet y seleccioná el JSON OAuth de tipo aplicación de escritorio. En Google Cloud habilitá Calendar API y configurá el consentimiento. Isla solicita acceso de solo lectura y consulta los próximos 15 minutos cada minuto. El token queda en `%LOCALAPPDATA%\Isla\google-token.json`. No publiques credenciales. Falta validar con una cuenta real. [Guía de Google](https://developers.google.com/workspace/calendar/api/quickstart/python).

Una isla de escritorio para Windows. Mirá qué agentes están trabajando, cuál espera una respuesta y qué está sonando en Spotify. Python y Qt, con conexiones locales y servicios opcionales que requieren autorización.

![Estados de la demo renderizados por Isla](../assets/preview.png)

## Probar en un minuto

1. Usá Windows 10 u 11 x64 con [Python 3.11 a 3.14 de 64 bits](https://www.python.org/downloads/windows/). Activá **Add Python to PATH** al instalar Python. Se necesita internet para descargar las dependencias la primera vez.
2. Cloná el repositorio o extraé todo el ZIP en una carpeta permanente. Hacé doble clic en **Demo.cmd** para probar seis conversaciones simuladas y música local de ejemplo sin conectar cuentas. La instalación inicial puede tardar unos minutos.
3. Hacé clic derecho en la isla y elegí **Demo · Cambiar escenario** para recorrer aviso, trabajo, música y reloj. Elegí **Salir de Isla** antes de cambiar de modo. Solo se ejecuta una instancia por usuario.
4. Abrí **Isla.cmd** para el uso diario. Sin fuentes activas vas a ver el reloj. **install.cmd** instala y abre este mismo modo. El entorno queda en `.venv` y no hace falta activar scripts de PowerShell.
5. Abrí **Conectar.cmd** para elegir Claude Code, Codex y/o Cursor. Revisá los archivos indicados y elegí I para instalar o Q para quitar. Reiniciá cada app y revisá los permisos de hooks. En Codex revisá `/hooks` y confiá solo en el comando de Isla que verificaste. Enviá un mensaje nuevo para comprobar el contador.

### Pedido listo para Claude o Codex

> Instalá este repositorio en Windows siguiendo AGENTS.md. Usá install.cmd --check, corré las pruebas y abrí Isla.cmd. Mostrame qué hooks agregaría para las apps instaladas y dejame elegir cuáles conectar. Conservá mi configuración y no apruebes permisos en mi nombre.

## Gestos y opciones

- Pasá el puntero por un logo para filtrar o por el reloj para ver el conjunto. La rueda recorre más de seis filas. Las cuatro últimas cifras hexadecimales distinguen chats de la misma carpeta.
- Pasá por la carátula para abrir el reproductor. Con música y sin sesiones, toda la isla abre música. Usá los botones de anterior, pausa/reproducción y siguiente. Hacé clic en la barra de volumen si está disponible.
- Un clic en el cuerpo fija el panel. Otro lo libera. El clic derecho o el icono de bandeja abre el menú. **Ver todas las sesiones** sigue disponible cuando ocultás los grupos.
- Elegí pantalla, tamaño, reloj, grupos visibles, Spotify, sonido doble, expansión automática e intensidad. Las preferencias se guardan solo fuera de la demo. Consultá [la guía visual](../GUIDANCE.md) para cambiar proporciones y colores.

## Alcance de las conexiones

| Fuente | Qué identifica Isla | Límites |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/hooks) | Sesión local, mensajes, actividad, fin de turno, permisos y avisos de inactividad | Requiere un cliente que ejecute los hooks locales. Los chats web de Claude quedan fuera. |
| [Codex](https://developers.openai.com/codex/hooks/) | Sesión local, actividad, permiso, fin de turno y cierre en clientes compatibles | La versión y la confianza en hooks determinan los eventos. El trabajo remoto no escribe en esta PC. |
| [Cursor](https://cursor.com/docs/agent/hooks) | Conversación y modelo declarado. Claude, Sonnet, Opus y Haiku suman a Claude. Codex explícito suma a Codex | Auto y otros modelos se agrupan en Cursor. No se deducen permisos a partir de silencios. |
| [Spotify de escritorio](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession) | Título, artista, carátula y transporte mediante Windows. Volumen de Spotify con Core Audio | Requiere sesión multimedia local identificable como Spotify. El navegador, Spotify Connect remoto o un dispositivo sin sesión de audio pueden carecer de controles. |

Cada contador incluye sesiones recientes. Tras finalizar un turno, la fila se conserva 5 minutos. Una sesión recién abierta vence a los 15 minutos, una en curso a las 4 horas y un aviso a las 24 horas sin novedades. El cierre explícito retira la fila. Los hooks no reconstruyen el historial ni abren automáticamente la conversación. Para contestar o autorizar algo, volvé a la aplicación de origen.

## Datos y reversión

El proceso de un hook recibe JSON por entrada estándar y devuelve un objeto vacío. Guarda en `%LOCALAPPDATA%\Isla\events.db` la fuente, el grupo, el último componente de la carpeta, un identificador resumido, el estado y las horas. Puede guardar el último mensaje para la vista previa. No guarda respuestas ni argumentos de herramientas en la base de eventos. El nombre de la carpeta puede ser sensible al compartir pantalla. Los registros antiguos se purgan al recibir eventos nuevos. Los hooks siguen registrando aunque cierres la ventana hasta que los quites.

Se modifican solo los archivos elegidos, con respaldo local `.isla-*.bak` cuando ya existen. Los respaldos pueden contener ajustes privados. Los archivos son `~/.claude/settings.json`, `~/.codex/hooks.json` y `~/.cursor/hooks.json`. Se respetan CLAUDE_CONFIG_DIR y CODEX_HOME. Se requiere JSON válido. Si movés el repo, reconectá para actualizar las rutas. No compartas los respaldos.

Para desinstalar, quitá primero las conexiones con **Conectar.cmd**, cerrá Isla y eliminá la carpeta del proyecto. Si querés borrar los datos locales, eliminá también `%LOCALAPPDATA%\Isla`.

## Diagnóstico y validación

Desde PowerShell en el repositorio, con Isla cerrada, ejecutá lo siguiente.

```powershell
.\install.cmd --check
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe hooks.py preview claude codex cursor
.\.venv\Scripts\python.exe isla.py --demo
```

En AtlasOS mantené disponible el audio de Windows y la API de sesiones multimedia para la música. Isla puede seguir mostrando el reloj y las sesiones si falla el acceso multimedia. La app no reinstala servicios ni modifica el sistema. Para ver errores de inicio ejecutá `.\.venv\Scripts\python.exe isla.py` desde la consola. Si un hook no aparece, comprobá la versión del cliente, su política de confianza y que encuentre `py -3` o `python` en su entorno.

Probado en Windows con Python 3.14 x64, instalación limpia, ventana real, render de demo, proceso de hook con datos sintéticos y enumeración multimedia sin Spotify activo. Quedan pendientes la reproducción con Spotify real, las sesiones en cada cliente, otras versiones de Windows y una matriz de instalaciones de AtlasOS. Ver [protocolo de prueba](../GUIDANCE.md#validación-manual).

Iconos de Claude, Codex y Cursor de [Lobe Icons](https://github.com/lobehub/lobe-icons), con [licencia MIT](../assets/LICENSE-icons). Las marcas pertenecen a sus titulares. El paisaje de demostración y la mascota se dibujan en Python.

## Microsoft Teams (opcional)

En el panel expandido, abrí el icono de deslizadores y elegí Teams. Se requiere registrar una aplicación pública en Microsoft Entra, habilitar flujo de cliente público y configurar permisos delegados Calendars.Read y Chat.Read. Usá su Application (client) ID en el diálogo. La organización puede exigir aprobación de un administrador. Isla usa acceso por código de dispositivo y mantiene el token en memoria hasta que expire o cierres la app. No compartas el código de acceso.

Isla consulta Microsoft Graph cada 30 segundos para avisar de reuniones en línea dentro de los próximos 15 minutos y cambios de vista previa en chats. La primera consulta establece la referencia de mensajes. El alcance depende de los permisos y de lo que Graph devuelva. No se descargan cuerpos de mensajes. Los avisos aparecen en la bandeja de Windows. Esta integración requiere validación con una cuenta real.

## Consumo y mensajes recientes

Al pasar el puntero por un grupo, Isla muestra tokens locales de hoy y de los últimos siete días. El anillo de Codex usa la cuota de cinco horas cuando el cliente la registra. Sin cuota disponible, el anillo representa la proporción de tokens de hoy sobre siete días. Estos datos cubren los registros locales disponibles y pueden diferir del panel del proveedor.

El título muestra el último mensaje disponible. Al pasar el puntero se muestra el texto completo. Los hooks guardan localmente el último mensaje de cada sesión para esta función. Se reemplaza al enviar otro y se elimina al cerrar la sesión o durante la limpieza de registros antiguos. Los registros originales de cada cliente se conservan según su propia configuración.

### Costos de API opcionales

Para consultar costos de una organización, iniciá Isla desde un entorno que tenga `ISLA_API_USAGE=1` y la clave administrativa correspondiente en `OPENAI_ADMIN_KEY` o `ANTHROPIC_ADMIN_KEY`. Las claves se envían únicamente al proveedor correspondiente y no se guardan en los archivos de Isla. Los importes se muestran en USD, por días UTC, con actualización cada diez minutos. Los permisos y la disponibilidad dependen de la organización. Los costos de API son independientes de las suscripciones de ChatGPT y Claude. Sin estas variables no se hacen consultas de costos.

## ChatGPT en el navegador

En Configuración, pulsá **+** junto a ChatGPT. La ventana permite copiar el código de emparejamiento y abrir la carpeta de la extensión. En Chrome o Edge, abrí la página de extensiones, activá el modo desarrollador y elegí **Cargar descomprimida**. Seleccioná `browser-extension`, abrí las opciones de Isla para ChatGPT y pegá el código. Recargá las pestañas de ChatGPT.

La extensión observa las conversaciones abiertas en chatgpt.com y comparte el identificador, el último mensaje y el estado con Isla mediante una conexión local autenticada. La interfaz de ChatGPT puede cambiar y afectar la detección. Para desconectar, pulsá el check de ChatGPT en Isla. Esto revoca el código y borra los registros de ChatGPT de Isla. La extensión también se puede quitar desde el navegador.

Claude Chat queda fuera de la detección. Claude Code conserva su conexión mediante hooks y la lectura de sesiones Code de escritorio.
