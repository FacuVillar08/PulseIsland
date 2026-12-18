# Instalación asistida en Windows

Trabajá desde la raíz extraída en una ruta permanente. Si el usuario pide instalar Isla, comprobá Python 3.11–3.14 x64 y ejecutá en PowerShell:

```powershell
.\install.cmd --check
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe hooks.py preview claude codex cursor
```

Si falta Python, explicá cómo obtenerlo desde python.org o usá el gestor de paquetes que autorice la persona. No se necesita elevar privilegios para Isla. No instales paquetes globales.

Para abrir la isla real ejecutá `.\Isla.cmd`. Si pidieron probarla con ejemplos usá `.\Demo.cmd` en su lugar. Cerrá la instancia anterior desde el menú antes de cambiar. Las simulaciones no demuestran sincronización real.

Con autorización para las apps indicadas, ejecutá `.\.venv\Scripts\python.exe hooks.py install claude codex cursor` incluyendo solo los nombres elegidos. Usá `remove` en lugar de `install` para desconectar. No cambies la confianza, las políticas de permisos ni los servicios. Recordá reiniciar los clientes y revisar sus hooks. Verificá un turno nuevo por app y distinguí resultados observados de simulaciones.

Para cambios de diseño leé GUIDANCE.md. Mantené local el almacenamiento, la ejecución breve de bridge.py y la separación de interfaz y multimedia.
