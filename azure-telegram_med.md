# mezubot: recordatorios de medicamentos con Azure Functions y Telegram

## 1. Objetivo
Un bot de Telegram que recuerde a varios usuarios tomar sus medicamentos e insista hasta recibir confirmación. Cada usuario registra y edita sus medicamentos desde el bot. El desarrollador decide quién puede usarlo.

También es un proyecto de portafolio, pensado para ampliarse con el tiempo.

## 2. Alcance

### Versión 2 (actual)
- Varios usuarios a la vez (previsto: entre 5 y 10), autorizados por el desarrollador mediante su `chat_id`.
- Cada usuario registra varios medicamentos con estos datos:

| Dato | Ejemplo | Validación |
|---|---|---|
| Nombre | Metformina | 1 a 40 caracteres |
| Gramaje | 500 mg | 1 a 30 caracteres |
| Cantidad por toma | 1 tableta | 1 a 30 caracteres |
| Cada cuántas horas | 12 | Entero de 1 a 72 |
| Hora de la primera toma | 07:00 | Formato de 24 horas |
| Urgente | Sí / No | Booleano |
| Intervalo entre recordatorios | 90 min | Múltiplo de 5, de 15 a 240 |
| Máximo de recordatorios por toma | 6 | Entero de 1 a 12 |

- Todo se puede editar, pausar o eliminar desde el bot.
- Cada aviso trae un botón "Ya la tomé" ligado a esa toma.
- Comandos:

| Comando | Acción |
|---|---|
| `/start`, `/ayuda` | Bienvenida y lista de comandos |
| `/nuevo` | Asistente para registrar un medicamento |
| `/medicamentos` | Lista los medicamentos con botones para ver, editar, pausar o eliminar |
| `/tome` | Confirma las tomas pendientes de la ventana actual (pregunta cuál si hay varias) |
| `/estado` | Estado de la toma actual y próxima toma de cada medicamento |
| `/deshacer` | Anula una confirmación de la ventana actual |
| `/cancelar` | Cancela el asistente en curso |

### Preparado para versiones futuras
El modelo de datos y el código ya dejan lugar para:
1. Tomas temporales (tratamientos con fecha de inicio y fin).
2. Reportes semanales.
3. Contactos de emergencia y notificaciones (retrasos y reportes).

Ver la sección 9.

## 3. Reglas de las tomas
Cada usuario tiene su zona horaria (por defecto `America/Mexico_City`). Los cálculos se hacen con la hora local "de reloj de pared".

### Horario de un medicamento
- El **ancla** es la fecha en que se registró (o se editó el horario) junto con la hora de la primera toma.
- Las tomas ocurren en `ancla + k × intervalo`, con `k` entero.
- Ejemplo: ancla 07:00 cada 8 horas → 07:00, 15:00, 23:00.

### Ventana de confirmación
Cada toma tiene una ventana que empieza **un tercio del intervalo antes** de la hora programada y termina **dos tercios después**. Las ventanas son consecutivas y no se traslapan.

| Intervalo | Toma | Ventana |
|---|---|---|
| 12 h | 07:00 | 03:00 a 14:59 |
| 12 h | 19:00 | 15:00 a 02:59 |
| 8 h | 15:00 | 12:20 a 20:19 |
| 24 h | 09:00 | 01:00 a 00:59 del día siguiente |

Con 12 horas se obtienen exactamente las ventanas de la versión 1.

Para saber a qué toma corresponde un momento `t`:

```
k = floor((t − ancla + intervalo/3) / intervalo)
programada = ancla + k × intervalo
```

### Recordatorios
- El primero se envía a la hora programada; los siguientes, cada *intervalo de recordatorio*.
- Se detienen al confirmar, al llegar al máximo de recordatorios o al cerrar la ventana.
- Si la toma se confirma antes de la hora programada, no se envía nada.
- El botón de un aviso antiguo confirma la toma de ese aviso, no la actual.
- Confirmar dos veces no crea registros duplicados.
- `/deshacer` reanuda los avisos en el siguiente horario de recordatorio, no de inmediato.
- Los medicamentos urgentes se marcan como tales en el aviso. En el futuro activarán la escalada a contactos de emergencia.

## 4. Control de acceso
- La variable `TELEGRAM_ALLOWED_CHAT_IDS` contiene los `chat_id` autorizados separados por comas (por ejemplo `111111,222222`).
- `TELEGRAM_ADMIN_CHAT_ID` (opcional) es el `chat_id` del desarrollador. Siempre tiene acceso y recibe las solicitudes de acceso.
- Si alguien no autorizado envía `/start`, el bot le responde con su `chat_id` para que lo comparta con el desarrollador y avisa al administrador. Cualquier otro mensaje no autorizado se ignora.
- Para dar o quitar acceso se edita la variable en Azure. La app se reinicia sola y no hace falta volver a desplegar.

## 5. Arquitectura

```mermaid
flowchart LR
    T["Timer trigger cada 5 min"] --> R["Función recordar"]
    R -->|"lee medicamentos y tomas"| S[("Table Storage")]
    R -->|"envía avisos"| TG["Telegram Bot API"]
    TG --> U(("Usuarios autorizados"))
    U -->|"botones y comandos"| TG
    TG -->|"webhook"| W["Función webhook HTTP"]
    W -->|"lee y escribe"| S
    W -->|"responde"| TG
```

| Componente | Responsabilidad |
|---|---|
| Función `recordar` (timer, `0 */5 * * * *`) | Por cada usuario autorizado y medicamento activo, decide si toca un aviso y lo envía |
| Función `webhook` (HTTP) | Valida y procesa comandos, botones y pasos de los asistentes |
| Table Storage | Usuarios, medicamentos, tomas y sesiones de conversación |
| Telegram Bot API | Mensajería |

### Lógica de `recordar`
1. Para cada usuario autorizado, obtener su zona horaria y sus medicamentos activos.
2. Calcular la toma de la ventana actual de cada medicamento.
3. Si ya está confirmada, seguir con el siguiente.
4. Calcular el número de recordatorio que corresponde: `j = floor((ahora − programada) / intervalo_recordatorio)`.
5. Enviar el aviso solo si `j` es menor que el máximo, la ventana sigue abierta y ese aviso no se envió antes (`avisos_enviados ≤ j`).
6. Guardar la toma con `avisos_enviados = j + 1`.

Como se guarda cuántos avisos se enviaron, una ejecución perdida del timer no provoca avisos repetidos ni ráfagas: solo se envía el aviso más reciente.

### Lógica de `webhook`
1. Validar el encabezado `X-Telegram-Bot-Api-Secret-Token` (401 si falla).
2. Validar que el `chat_id` esté autorizado.
3. Ejecutar el comando, el botón o el paso del asistente.
4. Responder siempre 200 tras validar el secreto, incluso si hubo un error interno, para que Telegram no reintente sin fin.

## 6. Datos
Cuatro tablas. `PartitionKey` es el `chat_id` del usuario, así los datos de cada persona quedan aislados y se consultan en una sola partición.

### `usuarios`
| Campo | Ejemplo | Descripción |
|---|---|---|
| `PartitionKey` | `usuarios` | Partición fija (son pocos usuarios) |
| `RowKey` | `123456789` | `chat_id` |
| `nombre` | `Oscar` | Nombre de Telegram |
| `zona_horaria` | `America/Mexico_City` | Zona para calcular horarios |
| `creado_en` | `2026-12-17T18:00:00Z` | UTC |

### `medicamentos`
| Campo | Ejemplo | Descripción |
|---|---|---|
| `PartitionKey` | `123456789` | `chat_id` |
| `RowKey` | `a1b2c3` | Identificador corto |
| `nombre`, `gramaje`, `cantidad` | `Metformina`, `500 mg`, `1 tableta` | Datos del medicamento |
| `intervalo_horas` | `12` | Cada cuántas horas |
| `ancla` | `2026-12-17T07:00` | Fecha y hora local de referencia |
| `urgente` | `true` | Marca el aviso y habilitará la escalada |
| `recordatorio_min` | `90` | Minutos entre recordatorios |
| `max_avisos` | `6` | Recordatorios máximos por toma |
| `activo` | `true` | `false` = pausado |
| `fecha_inicio`, `fecha_fin` | vacío | Para tomas temporales (futuro) |
| `creado_en` | `2026-12-17T18:00:00Z` | UTC |

### `tomas`
Un registro por toma con actividad (aviso enviado o confirmación).

| Campo | Ejemplo | Descripción |
|---|---|---|
| `PartitionKey` | `123456789` | `chat_id` |
| `RowKey` | `a1b2c3_202612170700` | Medicamento y hora local programada |
| `med_id`, `med_nombre` | `a1b2c3`, `Metformina` | El nombre se copia para reportes aunque se borre el medicamento |
| `programada_local` | `2026-12-17T07:00` | Hora local programada |
| `programada_utc` | `2026-12-17T13:00:00Z` | Para consultas por rango (reportes) |
| `estado` | `pendiente` / `confirmada` | Una toma pendiente con la ventana cerrada cuenta como omitida |
| `avisos_enviados` | `2` | Recordatorios ya enviados |
| `ultimo_aviso_en`, `confirmada_en` | `...Z` | UTC |

### `sesiones`
Guarda el paso actual de los asistentes (`/nuevo` y edición). Caduca a los 30 minutos.

| Campo | Ejemplo |
|---|---|
| `PartitionKey` / `RowKey` | `123456789` / `actual` |
| `flujo` / `paso` | `nuevo` / `hora` |
| `datos` | JSON con las respuestas parciales |
| `actualizado_en` | UTC |

## 7. Tecnologías
- Python 3.13, modelo de programación v2 de Azure Functions.
- Plan Flex Consumption.
- Azure Table Storage (`azure-data-tables`, `azure-identity` para identidad administrada).
- Telegram Bot API con `httpx`.
- VS Code y la extensión Azure Functions para desplegar; GitHub para el código.
- Pruebas con `unittest`, sin infraestructura (repositorio en memoria y Telegram simulado).

## 8. Seguridad, costos y límites
- El token, el secreto del webhook y la lista de `chat_id` viven en `.env` (local, excluido de Git y del paquete de despliegue) y en las variables de entorno de la Function App.
- Datos de salud: mantener el repositorio privado, no registrar nombres de medicamentos en los logs y dar acceso solo a personas de confianza.
- Timer cada 5 minutos: unas 8,640 ejecuciones al mes, muy por debajo de las 250,000 gratuitas de Flex Consumption. Mantener *always ready* en 0.
- Con 10 usuarios y unos 3 medicamentos cada uno, cada ejecución hace alrededor de 50 lecturas de Table Storage; el costo es de centavos al mes.
- Límite de 20 medicamentos por usuario.
- Azure for Students da 100 dólares de crédito por 12 meses. Si se agota o vence, los avisos dejan de llegar.

### Precauciones sobre el medicamento
- Cada usuario debe consultar a su médico o farmacéutico qué hacer si omite o retrasa una toma.
- El bot es un apoyo y puede fallar. Conviene conservar una alarma en el teléfono.

## 9. Diseño para las mejoras futuras

| Mejora | Qué ya existe | Qué falta |
|---|---|---|
| Tomas temporales | Campos `fecha_inicio` y `fecha_fin`; el cálculo de horarios ya ignora tomas fuera de ese rango | Pasos en `/nuevo` para elegir "temporal" y capturar las fechas |
| Reportes semanales | Tabla `tomas` con `estado`, `programada_utc` y `med_nombre`; método `list_doses` por rango | Nuevo timer semanal (por ejemplo `0 0 9 * * 1`) que cuente confirmadas, tardías y omitidas, y comando `/reporte` |
| Contactos de emergencia | Bandera `urgente` y contador `avisos_enviados` por toma | Tabla `contactos` (`PartitionKey` = `chat_id` del paciente, `RowKey` = id, `contacto_chat_id`, `notificar_retrasos`, `notificar_reportes`) y llamada a la escalada cuando una toma urgente agota sus avisos |

Notas para los contactos de emergencia:
- Telegram solo permite que un bot escriba a quien antes le envió `/start`. El contacto tendrá que iniciar el bot una vez.
- Los contactos necesitarán un rol aparte (recibir avisos sin usar las funciones de paciente), por ejemplo con una lista `TELEGRAM_CONTACT_CHAT_IDS` o una invitación con código.

## 10. Casos de prueba

| Caso | Resultado esperado |
|---|---|
| 12 h, `/tome` a las 6:50 | No hay avisos esa mañana |
| 12 h, sin confirmar a las 8:30 | Llega el segundo aviso |
| 12 h, confirmar a la 1:00 | Se registra la toma de las 19:00 del día anterior |
| 12 h, `/tome` a las 2:59 y a las 3:00 | Cuentan para la toma de la noche y de la mañana, respectivamente |
| 8 h, ancla 07:00, a las 15:00 | Aviso de la toma de las 15:00 |
| Timer perdido entre 7:00 y 8:40 | Solo se envía el aviso 2, sin repetir el 1 |
| `/deshacer` | Los avisos se reanudan en el siguiente horario |
| Botón de un aviso antiguo | Confirma la toma de ese aviso |
| Dos usuarios con el mismo medicamento | Cada uno ve y confirma solo lo suyo |
| Medicamento pausado | No genera avisos |
| `/start` desde un `chat_id` no autorizado | Recibe su `chat_id`; el administrador es notificado |
| Otro mensaje desde un `chat_id` no autorizado | Se ignora |
| Asistente `/nuevo` con datos inválidos | Pide el dato de nuevo sin perder lo capturado |

## 11. Plan de trabajo
- [x] Versión 1: un usuario, una toma fija, webhook y timer.
- [x] Versión 2: varios usuarios, medicamentos editables desde el bot y horarios configurables.
- [ ] Desplegar la versión 2 y probar varios días con 2 o 3 usuarios.
- [ ] Tomas temporales.
- [ ] Reportes semanales.
- [ ] Contactos de emergencia y opciones de notificación.
- [ ] Despliegue automático con GitHub Actions.
