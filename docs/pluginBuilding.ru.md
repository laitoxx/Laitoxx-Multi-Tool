## Русский
### Начало работы

Плагины Laitoxx пишутся на **Lua** и выполняются внутри безопасной песочницы. Каждый плагин - это один файл `.lua` в папке `lua_plugins/`. Приложение автоматически находит плагины при запуске.

**Быстрый старт:**
1. Откройте **Конструктор плагинов** в боковой панели
2. Заполните метаданные (имя, автор, описание, тип, целевая ОС)
3. Напишите код в встроенном редакторе с подсветкой синтаксиса
4. Сохраните - плагин сразу появится в категории **Плагины**

Или вручную: скопируйте `lua_plugins/_template.lua`, переименуйте, отредактируйте, перезапустите приложение.

> Файлы, начинающиеся с `_` (например `_template.lua`), игнорируются загрузчиком плагинов.

---

### Структура плагина

Каждый плагин должен возвращать таблицу с метаданными и хотя бы одной функцией-обработчиком:

```lua
local plugin = {
    id          = "my_plugin",        -- Уникальный ID (без пробелов, в нижнем регистре)
    name        = "Мой Плагин",       -- Отображаемое имя в UI
    description = "Что он делает.",    -- Показывается в подсказке
    author      = "Ваше Имя",
    version     = "1.0",
    type        = "search",           -- "search" | "processor" | "formatter" | "passive_scanner"

    -- Опционально: настраиваемые параметры
    config_schema = {
        { key = "api_key",     label = "API-ключ",       type = "string",  default = "" },
        { key = "max_results", label = "Макс. результатов", type = "number",  default = 10 },
        { key = "verbose",     label = "Подробный режим",  type = "boolean", default = false },
    },
}

function plugin.search(query, options)
    -- Ваша логика здесь
    return "строка результата"
end

return plugin  -- ВАЖНО: всегда возвращайте таблицу плагина
```

---

### Типы плагинов

| Тип | Основная функция | Применение |
|-----|-----------------|-----------|
| `search` | `plugin.search(query, options)` | Запросы к внешним API, базам данных, OSINT-источникам |
| `processor` | `plugin.process(data, options)` | Преобразование, обогащение или анализ данных |
| `formatter` | `plugin.format(data, options)` | Экспорт результатов в CSV, JSON, другие форматы |
| `passive_scanner` | `plugin.scan(target, options)` | Анализ входных данных без сетевых запросов |

> Совет: можно определить несколько функций. Например, плагин-процессор может также определить `plugin.search` как алиас.

---

### Справочник Host API

Все функции хоста вызываются через двоеточие: `host:метод(аргументы)`.

#### Вывод

| Функция | Описание |
|---------|----------|
| `host:print(...)` | Вывести текст в область результатов (отображается в UI) |
| `host:log(message, level)` | Записать в лог + вывод. Уровни: `"info"`, `"warn"`, `"error"`, `"debug"` |

#### HTTP-запросы

| Функция | Описание |
|---------|----------|
| `host:http_get(url, timeout, headers)` | GET-запрос. Возвращает `body` или `nil, ошибка` |
| `host:http_post(url, data, timeout, headers, content_type)` | POST-запрос. Возвращает `body` или `nil, ошибка` |

```lua
-- Пример GET
local body, err = host:http_get("https://api.example.com/data?q=" .. host:url_encode(query), 15)
if not body then
    return nil, "Запрос не удался: " .. (err or "неизвестная ошибка")
end

-- Пример POST с JSON
local payload = host:json_encode({ query = query, limit = 10 })
local body, err = host:http_post("https://api.example.com/search", payload, 15)
```

#### JSON

| Функция | Описание |
|---------|----------|
| `host:json_decode(string)` | Разобрать JSON-строку в таблицу Lua. Возвращает `table` или `nil, ошибка` |
| `host:json_encode(table)` | Конвертировать таблицу Lua в JSON-строку. Возвращает `string` или `nil, ошибка` |

```lua
local data, err = host:json_decode(body)
if not data then
    return nil, "Ошибка парсинга JSON: " .. (err or "неизвестно")
end

host:print("Имя: " .. tostring(data.name))
host:print("Количество: " .. tostring(data.results))
```

#### Файловая система (в песочнице)

Все файловые операции ограничены директорией плагина. Обход пути заблокирован.

| Функция | Описание |
|---------|----------|
| `host:read_file(path)` | Прочитать содержимое файла. Возвращает `string` или `nil, ошибка` |
| `host:write_file(path, content)` | Записать содержимое в файл. Возвращает `true` или `nil, ошибка` |
| `host:file_exists(path)` | Проверить существование файла. Возвращает `boolean` |

```lua
-- Сохранить результаты в файл внутри директории плагина
host:write_file("last_results.json", host:json_encode(results))

-- Прочитать кэшированные данные
local cached = host:read_file("cache.json")
if cached then
    local data = host:json_decode(cached)
end
```

#### Конфигурация

| Функция | Описание |
|---------|----------|
| `host:get_config(key)` | Получить значение настройки, установленной пользователем |
| `host:get_all_config()` | Получить все значения настроек как таблицу |

```lua
local api_key = host:get_config("api_key")
if not api_key or api_key == "" then
    return nil, "Установите API-ключ в настройках плагина (ПКМ по плагину)."
end
```

#### Утилиты

| Функция | Описание |
|---------|----------|
| `host:hash(text, algorithm)` | Хеширование текста. Алгоритмы: `"md5"`, `"sha1"`, `"sha256"`, `"sha512"` и др. |
| `host:extract_iocs(text)` | Извлечение IOC (URL, домены, IP, email, телефоны, хэши, CVE, BTC/ETH/XNO, имена файлов) с поддержкой defang. Возвращает список `{kind, value}` |
| `host:base64_encode(text)` | Base64 кодирование |
| `host:base64_decode(text)` | Base64 декодирование. Возвращает `string` или `nil, ошибка` |
| `host:url_encode(text)` | URL-кодирование (percent encoding) |
| `host:url_decode(text)` | URL-декодирование |
| `host:sleep(seconds)` | Пауза выполнения (максимум 60 секунд) |
| `host:get_tool_version()` | Возвращает версию Laitoxx |
| `host:get_platform()` | Возвращает `"Windows"`, `"Linux"` или `"Darwin"` |

#### Кэш (в памяти, на время сессии)

| Функция | Описание |
|---------|----------|
| `host:cache_get(key)` | Получить кэшированное значение (теряется при перезапуске) |
| `host:cache_set(key, value)` | Установить кэшированное значение |
| `host:cache_clear()` | Очистить все кэшированные значения |

#### Graph API (Графы)

Плагины могут строить интерактивные графы (диаграммы связей), которые открываются во встроенном Редакторе графов. Когда плагин вызывает `host:graph_save()`, пользователю предлагается открыть граф.

| Функция | Описание |
|---------|----------|
| `host:graph_create(name, direction)` | Создать новый граф. `direction`: `"TD"`, `"LR"`, `"RL"`, `"BT"`. Возвращает `graph_id` |
| `host:graph_add_node(gid, label, node_type, shape, style, description)` | Добавить ноду. Возвращает `node_id` или `nil, ошибка` |
| `host:graph_add_edge(gid, src_id, tgt_id, label, edge_type, line_type, style)` | Добавить связь. Возвращает `edge_id` или `nil, ошибка` |
| `host:graph_find_node(gid, label)` | Найти ноду по метке. Возвращает `node_id` или `nil` |
| `host:graph_get_nodes(gid)` | Получить все ноды как таблицу `{id, label, type}` |
| `host:graph_save(gid, filename)` | Сохранить граф в JSON-файл. Возвращает `filepath` или `nil, ошибка`. **Вызывает запрос «Открыть граф?»** |
| `host:graph_set_direction(gid, direction)` | Изменить направление графа |
| `host:graph_node_set_style(gid, node_id, style)` | Переопределить CSS-стиль ноды |
| `host:graph_node_set_shape(gid, node_id, shape)` | Переопределить форму ноды |
| `host:graph_get_node_types()` | Получить доступные типы нод и их стили по умолчанию |

**Типы нод:** `"Person"`, `"Email"`, `"Phone"`, `"Website"`, `"Company"`, `"IP"`, `"Address"`, `"Document"`, `"Custom"`

**Формы:** `"rect"`, `"round"`, `"circle"`, `"diamond"`, `"hexagon"`, `"flag"`, `"trapez"`

**Типы линий:** `"-->"` (стрелка), `"==>"` (толстая), `"-.->"` (пунктир), `"---"` (без стрелки), `"<-->"` (двойная)

**Стиль** - строка CSS, например: `"fill:#FFD700,stroke:#8B4513,stroke-width:2px,color:#000"`

```lua
-- Пример использования Graph API
local gid = host:graph_create("Моё расследование", "LR")

-- Добавляем ноды с кастомными стилями
local n1 = host:graph_add_node(gid, "Иванов И.И.", "Person", "round",
    "fill:#FFD700,stroke:#8B4513,stroke-width:2px,color:#000", "Основная цель")
local n2 = host:graph_add_node(gid, "ivanov@example.com", "Email", "rect",
    "fill:#ADD8E6,stroke:#1E90FF,stroke-width:2px,color:#000")
local n3 = host:graph_add_node(gid, "+7-999-123-4567", "Phone", "rect",
    "fill:#98FB98,stroke:#228B22,stroke-width:2px,color:#000")

-- Добавляем связи с подписями
host:graph_add_edge(gid, n1, n2, "личная почта", "Connected", "-->")
host:graph_add_edge(gid, n1, n3, "мобильный", "Connected", "-->")

-- Сохраняем - пользователю будет предложено открыть граф
host:graph_save(gid, "investigation.graph.json")
```

> **Совет:** Определите таблицу `graph_styles` в вашем плагине, чтобы хранить все определения цветов/форм в одном месте. См. плагин LeakOSINT для полного примера с автоопределением типов данных.

---

### Обработка ошибок

Используйте паттерн `nil, "сообщение об ошибке"` для сигнализации об ошибках:

```lua
function plugin.search(query, options)
    if not query or query == "" then
        return nil, "Запрос не может быть пустым."
    end

    local body, err = host:http_get(url, 10)
    if not body then
        return nil, "HTTP-запрос не удался: " .. (err or "неизвестная ошибка")
    end

    -- Для безопасного выполнения рискованного кода:
    local ok, result = pcall(function()
        -- код, который может упасть
        return some_operation()
    end)
    if not ok then
        host:log("Внутренняя ошибка: " .. tostring(result), "error")
        return nil, "Что-то пошло не так."
    end

    return result
end
```

---

### Возвращаемые значения

Функция-обработчик может возвращать:

| Тип возврата | Что происходит |
|-------------|---------------|
| `string` | Отображается напрямую в области вывода |
| `table` | Автоматически конвертируется в форматированный JSON |
| `nil` | Ничего не отображается (используйте `host:print()` для вывода) |
| `nil, "ошибка"` | Сообщение об ошибке показывается пользователю |

---

### Схема конфигурации

Определите `config_schema` в таблице плагина, чтобы пользователи могли настраивать параметры через UI (ПКМ → Настройки плагина):

```lua
config_schema = {
    { key = "api_key",     label = "API-ключ",              type = "string",  default = "" },
    { key = "timeout",     label = "Таймаут (сек)",          type = "number",  default = 15 },
    { key = "show_raw",    label = "Показывать сырые данные", type = "boolean", default = false },
}
```

Поддерживаемые типы: `"string"`, `"number"`, `"boolean"`.

Доступ к значениям через `host:get_config("имя_ключа")`.

---

### Плагины для конкретных ОС

Если плагин работает только на определённых операционных системах:

```lua
function plugin.search(query, options)
    local platform = host:get_platform()
    if platform ~= "Windows" then
        return nil, "Этот плагин работает только на Windows."
    end
    -- Логика для Windows
end
```

Конструктор плагинов может автоматически сгенерировать эту проверку при выборе целевой ОС.

---

### Правила песочницы

Плагины выполняются в ограниченном окружении Lua. **Доступно**:

- `print`, `type`, `tostring`, `tonumber`
- `pairs`, `ipairs`, `next`, `select`, `unpack`
- `pcall`, `xpcall`, `error`, `assert`
- `rawget`, `rawset`, `rawequal`, `rawlen`
- `setmetatable` (без `__gc`), `getmetatable`
- собственные копии `string.*`, `table.*`, `math.*`, `utf8.*` (без `string.dump`)
- `require` для модулей проекта и SDK `ltx`
- Все функции `host:*`

**НЕ доступно**:

- `io`, `os`, `debug`, `coroutine`, `collectgarbage` и `package`
- `load`, `loadfile`, `dofile` и предкомпилированный байткод
- объекты Python, кроме публичных методов `host`
- общая метатаблица строк (`getmetatable("")` возвращает `false`)

Лимиты одного запуска:

| Лимит | Значение |
|-------|----------|
| Время | 600 с, включая HTTP и `host:sleep` |
| Память Lua | 64 МБ |
| Инструкции | 2 млрд |
| Вывод и результат | по 4 МБ |
| HTTP | 500 запросов, 5 редиректов, ответ 2 МБ, тело запроса 1 МБ, 64 заголовка |
| Файлы | 5 МБ на чтение или запись, всего 32 МБ и 256 записанных файлов |
| Поиск по шаблону | строка до 4 МБ, шаблон до 512 символов |
| Значения между Lua и host | вложенность 64, 200 000 элементов |

Отмена задачи в интерфейсе останавливает плагин. `pcall` не может перехватить
остановку песочницы: после превышения лимита каждый защищённый вызов пробрасывает
ошибку дальше.

Сетевые запросы проверяются на каждом шаге, включая редиректы. Блокируются
loopback, частные, link-local, multicast адреса и адреса облачных метаданных, а
также однословные имена и имена `.local`/`.internal`, схемы кроме HTTP(S) и URL с
учётными данными. Плагин не может задавать заголовки `Host`, `Connection` и
заголовки прокси. `host:write_file` отказывается записывать исходники Lua,
исполняемые файлы, скрипты и `plugin.json`, поэтому плагин не может переписать
собственный код.

Манифест может сузить или расширить эти правила полем `permissions`:

```json
"permissions": {
  "network": ["api.example.org"],
  "local_network": false,
  "filesystem": "read"
}
```

`network` принимает `true` (публичные хосты, по умолчанию), `false` или список
разрешённых хостов вместе с их поддоменами. `local_network: true` разрешает
частные и loopback адреса; используйте его только для инструментов, работающих
в вашей собственной лаборатории. `filesystem` принимает `write` (по умолчанию),
`read` или `none`.

---

### Лучшие практики

1. **Всегда проверяйте входные данные** - проверяйте, что `query` не nil и не пустой
2. **Обрабатывайте ошибки HTTP** - всегда проверяйте второе возвращаемое значение
3. **Используйте `host:print()`** для обновлений прогресса при долгих операциях
4. **Держите плагины сфокусированными** - один плагин, одна задача
5. **Используйте `config_schema`** для API-ключей вместо хардкода
6. **Используйте `local`** для всех переменных, чтобы не засорять песочницу
7. **Возвращайте понятные ошибки** - объясните, что пошло не так и как исправить
8. **Используйте `host:cache_set/get`** чтобы избежать лишних API-вызовов в рамках сессии
9. **Учитывайте rate limits** - используйте `host:sleep()` между частыми API-запросами
10. **Проверяйте синтаксис** - нажмите «Проверить синтаксис» перед сохранением

---

### Полный пример: плагин поиска по API

```lua
local plugin = {
    id          = "shodan_search",
    name        = "Shodan Search",
    description = "Поиск хостов и сервисов в Shodan.",
    author      = "Community",
    version     = "1.0",
    type        = "search",

    config_schema = {
        { key = "api_key", label = "Shodan API Key", type = "string", default = "" },
    },
}

function plugin.search(query, options)
    if not query or query == "" then
        return nil, "Введите IP-адрес или поисковый запрос."
    end

    local api_key = host:get_config("api_key")
    if not api_key or api_key == "" then
        return nil, "Нужен API-ключ Shodan. ПКМ по плагину → Настройки плагина."
    end

    host:print("Поиск в Shodan: " .. query)

    local url = "https://api.shodan.io/shodan/host/" .. host:url_encode(query)
        .. "?key=" .. host:url_encode(api_key)

    local body, err = host:http_get(url, 15)
    if not body then
        return nil, "Запрос к Shodan не удался: " .. (err or "неизвестная ошибка")
    end

    local data, err = host:json_decode(body)
    if not data then
        return nil, "Ошибка парсинга ответа: " .. (err or "неизвестно")
    end

    if data.error then
        return nil, "Ошибка Shodan: " .. tostring(data.error)
    end

    local lines = {
        "=== Результаты Shodan ===",
        "",
        "IP:       " .. tostring(data.ip_str or query),
        "Орг:      " .. tostring(data.org or "N/A"),
        "ОС:       " .. tostring(data.os or "N/A"),
        "Порты:    " .. table.concat(data.ports or {}, ", "),
        "Страна:   " .. tostring(data.country_name or "N/A"),
        "Город:    " .. tostring(data.city or "N/A"),
        "",
    }

    if data.data then
        lines[#lines + 1] = "Сервисы:"
        for i, svc in ipairs(data.data) do
            lines[#lines + 1] = string.format(
                "  %d/%-5s %s",
                svc.port or 0,
                tostring(svc.transport or "tcp"),
                tostring(svc.product or svc.module or "unknown")
            )
            if i >= 20 then
                lines[#lines + 1] = "  ... (обрезано)"
                break
            end
        end
    end

    lines[#lines + 1] = ""
    lines[#lines + 1] = "========================="
    return table.concat(lines, "\n")
end

return plugin
```

---

### Сниппеты в конструкторе

Конструктор плагинов предлагает готовые блоки кода через кнопку **«Вставить сниппет»**:

| Сниппет | Описание |
|---------|----------|
| HTTP GET Request | GET-запрос с обработкой ошибок |
| HTTP POST Request | POST-запрос с JSON-телом |
| Parse JSON Response | Парсинг JSON-ответа |
| GET + Parse JSON (Full) | Полный цикл: запрос → парсинг → обработка |
| Check Config Value | Проверка API-ключа из настроек |
| Format Output Lines | Построение многострочного вывода |
| Error Handling (pcall) | Безопасное выполнение через pcall |
| File-based Cache | Файловое кэширование |
| Iterate Over Results | Цикл по таблице результатов |
| Hash Data | Хеширование данных |

Каждый сниппет имеет настраиваемые поля и предпросмотр кода перед вставкой.