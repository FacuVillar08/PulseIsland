# Isla · Guía de producto y diseño

## Propósito

Cuando hay varias conversaciones abiertas, la persona debería poder reconocer de un vistazo cuál espera una decisión, desde cuándo y en qué aplicación. La música es secundaria. La isla ocupa el centro superior del monitor elegido y deja el foco en el trabajo.

Las cinco referencias del proyecto definen la silueta, la jerarquía y el reproductor. La guía de [Live Activities de Apple](https://developer.apple.com/design/human-interface-guidelines/live-activities) orienta el uso de presentaciones mínimas, compactas y expandidas. Esta implementación adapta esas ideas al puntero y a las ventanas de Windows.

## Estados y proporciones de referencia

| Vista | Tamaño lógico | Contenido |
| --- | --- | --- |
| Reposo | 124 × 36 | Hora centrada, sin adornos |
| Compacta | 212 × 36 | Indicador de cinco puntos, hora y tapa de 24 px |
| Aviso | 212 × 36 | Mascota, «needs you», espera transcurrida y carátula si existe |
| Música | 340 × 120 | Tapa de 96 px, dos líneas, controles y volumen cuando esté disponible |
| Sesiones | 366 × 102 a 332 | Fuente, proyecto, identificador corto, estado y antigüedad |
| Grupo lateral | 49 × 30 | Cantidad a la izquierda del logo, Claude junto a la isla, luego Codex y Cursor |

La parte superior queda al ras de la pantalla. Un hombro cóncavo de 12 px enlaza el borde superior con los laterales. El radio inferior crece hasta 21 px. La expansión conserva inmóvil el centro superior. La transición de 340 ms desacelera al llegar. El puntero debe quedarse unos 180 ms antes de abrir y puede salir brevemente sin cerrar el panel.

## Jerarquía y comportamiento

- Fondo carbón #090909, texto blanco y metadatos gris claro. Usar Segoe UI Variable Text, 11–15 px lógicos. Truncar títulos largos antes de invadir el estado.
- En música, tomar dos tonos de la tapa y difuminarlos bajo el texto. Conservar negro en el perímetro. El paisaje de demo usa luz cálida y rosa. Una sesión sin portada muestra una nota.
- Permisos primero, luego espera, trabajo y sesiones recientes. Reservar naranja para urgencias y ámbar para espera. Un aviso repetido conserva la hora original. Mantener texto de estado visible además del color.
- Baja deja quieta la mascota. Media saluda durante cinco segundos. Alta continúa hasta el cambio de estado. Sonido y expansión automática son independientes y vienen apagados. La expansión no debe robar el teclado.
- Preferir un grupo por proveedor. Con cuatro sesiones Claude se muestra un 4 y un logo. Al abrirlo, cada conversación tiene su fila. Con cero grupos queda disponible el menú general.

## Personalización

En el modo normal, el menú ofrece escala de 85, 100, 115 o 130 %, visibilidad, pantalla y avisos. El tamaño recomendado es 100 %. Para cambiar la paleta o las proporciones, activá **Modo avanzado**, salí de Isla y editá los campos correspondientes en `%LOCALAPPDATA%\Isla\style.json`. Conservá el resto de las claves.

```json
{
  "advanced": true,
  "width": 1.1,
  "height": 1.0,
  "black": "#0b0b0d",
  "accent": "#ffc16b"
}
```

Usá valores decimales para ancho y alto. Los multiplicadores se limitan entre 0.8 y 1.6 para mantener controles accesibles en pantalla. Se aplican al conjunto, incluidos texto y logos. Reiniciá para verlos. **Restablecer diseño** recupera los valores originales. Para variantes más profundas, modificá la geometría de `art.notch`, los estados de `Island.goal` y el dibujo de los paneles en `isla.py`. Los nuevos proveedores necesitan eventos verificables, un identificador estable y un logo con procedencia documentada.

## Señales de alerta

- Rectángulos flotantes, margen superior, bordes rígidos, amarillos planos, halos sin límite, saltos de posición o parpadeos intensos.
- Reproducir sonido por cada herramienta, marcar un chat como urgente sin evento explícito o tapar una sesión fijada porque llegó otra.
- Contar cada mensaje como una sesión, atribuir Auto a Claude, inferir actividad leyendo transcripciones o registrar credenciales.
- Aprobar permisos desde el widget, reemplazar ajustes de terceros o controlar el volumen maestro cuando falta Spotify.
- Consultar la red para detectar sesiones o bloquear el hilo gráfico mientras se obtiene la carátula.

## Validación manual

1. Abrir la demo a 100, 125 y 150 % de escala de Windows. Verificar borde superior, esquinas transparentes, clics fuera de la isla y monitores con coordenadas negativas.
2. Recorrer los escenarios y probar fijación, cambio de grupo, clic derecho, reloj sin iconos, aviso silencioso y alta intensidad. Confirmar que el editor mantiene el foco al expandir automáticamente.
3. Con conexiones aceptadas, iniciar tres chats de Cursor con Claude declarado y uno de Claude Code. Esperar cuatro filas en Claude. Sumar dos conversaciones de Codex y confirmar que responder en una no modifica la otra.
4. Provocar una solicitud legítima de permiso en un cliente compatible. Verificar antigüedad y resolución en la app de origen. Confirmar que una negativa no se interpreta como aprobación.
5. Reproducir una pista localmente en Spotify, alternar pausa y siguiente, cambiar volumen y verificar que otras aplicaciones conservan su nivel. Cerrar Spotify y comprobar que desaparece la tapa.
6. Repetir en Windows estándar y AtlasOS. Registrar versión, servicios disponibles, latencia, consumo en reposo y posibles diferencias de escala. Quitar los hooks y verificar que los demás siguen presentes.
