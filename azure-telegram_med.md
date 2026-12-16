# Recordatorio de medicamento con Azure Functions y Telegram

## 1. Objetivo
Un bot de Telegram que recuerde tomar un medicamento dos veces al día (una cada 12 horas) e insista cada hora y media hasta recibir confirmación. Si la toma se confirma antes del primer aviso, no se envía ningún mensaje.

También es un proyecto de portafolio, pensado para ampliarse con el tiempo.

## 2. Alcance

### Versión 1
- Un solo usuario y un solo medicamento.
- Dos tomas diarias: 7:00 a.m. y 7:00 p.m.
- Recordatorios cada 90 minutos mientras no haya confirmación.
- Botón "Ya la tomé" en cada aviso, ligado a esa toma.
- Comandos:

| Comando | Acción |
|---|---|
| `/tome` | Confirma la toma de la ventana actual |
| `/estado` | Muestra si la toma actual está confirmada |
| `/deshacer` | Anula la confirmación de la toma actual |

### Fuera de la versión 1
Historial y estadísticas, horarios configurables, varios medicamentos, varios usuarios y panel web.

## 3. Reglas de las tomas
Todas las horas son de `America/Mexico_City`.

| Toma | Ventana de confirmación | Avisos si no se confirma |
|---|---|---|
| Mañana (`am`) | 3:00 a 14:59 | 7:00, 8:30, 10:00, 11:30, 13:00, 14:30 |
| Noche (`pm`) | 15:00 a 2:59 | 19:00, 20:30, 22:00, 23:30, 1:00, 2:30 |

- Al cerrar la ventana dejan de enviarse avisos de esa toma.
- El botón de un aviso antiguo confirma la toma de ese aviso, no la actual.
- Confirmar dos veces no crea registros duplicados.

### Cómo identificar la toma
Se restan 3 horas a la hora local:
- Si el resultado es antes de las 12:00, la toma es `am`; si no, `pm`.
- La fecha del resultado es la fecha de la toma.

Ejemplo: la 1:00 a.m. del 16 de diciembre menos 3 horas es las 22:00 del día 15, así que corresponde a `2026-12-15_pm`.

## 4. Arquitectura

```mermaid
flowchart LR
    T[Timer trigger<br>cada 30 min] --> R[Función recordar]
    R -->|consulta| S[(Table Storage)]
    R -->|envía aviso| TG[Telegram Bot API]
    TG --> U((Usuario))
    U -->|botón o comando| TG
    TG -->|webhook| W[Función webhook<br>HTTP trigger]
    W -->|guarda o borra| S
    W -->|responde| TG
```

| Componente | Responsabilidad |
|---|---|
| Azure Functions | Ejecutar el código cuando ocurre un evento |
| Función `recordar` (timer) | Decidir si toca aviso y enviarlo |
| Función `webhook` (HTTP) | Recibir botones y comandos |
| Table Storage | Guardar las confirmaciones |
| Telegram Bot API | Mensajería |

### Lógica de `recordar`
1. Obtener la hora local.
2. Identificar la toma.
3. Calcular los minutos desde el inicio de los avisos (7:00 o 19:00), redondeando a la media hora.
4. Continuar solo si el valor está entre 0 y 450 y es múltiplo de 90.
5. Si la toma ya está confirmada, terminar.
6. Enviar el aviso con el botón.

Programación del timer: `0 */30 * * * *`.

### Lógica de `webhook`
1. Validar el encabezado `X-Telegram-Bot-Api-Secret-Token`.
2. Validar que el `chat_id` sea el autorizado.
3. Ejecutar el botón o comando.
4. Responder por Telegram.

## 5. Datos
Tabla `tomas`, con un registro por toma confirmada:

| Campo | Ejemplo | Descripción |
|---|---|---|
| `PartitionKey` | `usuario1` | Permite agregar usuarios después |
| `RowKey` | `2026-12-15_am` | Fecha y toma |
| `confirmada_en` | `2026-12-15T12:50:00Z` | Momento de confirmación, en UTC |

Que no exista el registro significa que la toma está pendiente.

## 6. Tecnologías
- Python 3.13, modelo de programación v2 de Azure Functions.
- Plan Flex Consumption.
- Azure Table Storage (`azure-data-tables`).
- Telegram Bot API.
- VS Code, Azure Functions Core Tools y Azurite para pruebas locales.
- GitHub para el código.

## 7. Seguridad
- Guardar el token del bot, el secreto del webhook y el `chat_id` en la configuración de la app.
- En local, usar `local.settings.json` y excluirlo de Git.

## 8. Costos y límites
- El timer se ejecuta unas 1,500 veces al mes.
- Flex Consumption incluye 250,000 ejecuciones y 100,000 GB-segundos gratis al mes. Dejar desactivadas las instancias *always ready*.
- El almacenamiento y los registros pueden consumir una pequeña parte del crédito.
- Azure for Students da 100 dólares de crédito por 12 meses. Si se agota o vence, los servicios se deshabilitan y los avisos dejan de llegar.
- Verificar las regiones permitidas en Azure Policy antes de crear recursos.

## 9. Precauciones sobre el medicamento
- Preguntar al médico o farmacéutico cuánto deben separarse las tomas y qué hacer si se omite o se retrasa una.
- Una confirmación tardía puede dejar muy cerca la siguiente toma.
- El bot es un apoyo y puede fallar. Conservar una alarma en el teléfono, al menos durante las pruebas.

## 10. Plan de trabajo
- [ ] Crear el bot con BotFather y enviar un mensaje desde Python.
- [ ] Programar la lógica de ventanas y probarla en local.
- [ ] Agregar Table Storage y el webhook.
- [ ] Desplegar en Azure y registrar el webhook.
- [ ] Probar durante varios días.
- [ ] Escribir el README.

## 11. Casos de prueba

| Caso | Resultado esperado |
|---|---|
| `/tome` a las 6:50 | No hay avisos por la mañana |
| Sin confirmar a las 8:30 | Llega el segundo aviso |
| Confirmar a las 9:00 | No hay más avisos de la mañana |
| Confirmar a la 1:00 | Se registra la toma `pm` del día anterior |
| `/tome` a las 2:59 y a las 3:00 | Cuentan para `pm` y `am`, respectivamente |
| `/deshacer` | Se reanudan los avisos en el siguiente horario |
| Mensaje de otro `chat_id` | Se ignora |

## 12. Mejoras futuras
1. Historial y reporte semanal.
2. Horarios configurables desde Telegram.
3. Varios medicamentos.
4. Despliegue automático con GitHub Actions.
5. Varios usuarios.
6. Panel web.
