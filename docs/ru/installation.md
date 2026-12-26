# Установка и проверка — 0.1.51

[Руководство](user_manual.md) · [Обновление](upgrade.md) · [English](../installation.md) · [Українська](../uk/installation.md)

Это частная тестовая сборка для NetBox 4.7.x, не опубликованная в PyPI. Используйте прилагаемый wheel или архив исходников и поддерживаемую NetBox версию Python. Нужны PostgreSQL, Redis и работающий обработчик NetBox. Проверено на NetBox 4.7.6 / Zabbix 7.0.32. Перед установкой сохраните базу и конфигурацию. Сохраните остальные плагины и их настройки.

## Общая конфигурация

Добавьте плагин в PLUGINS и настройку в PLUGINS_CONFIG:

```python
PLUGINS = [
    # existing plugins ...
    'netbox_zabbix_connector',
]
PLUGINS_CONFIG = {
    # existing plugin settings ...
    'netbox_zabbix_connector': {
        'inventory_scheduler_interval_minutes': 1,
        'backgroundsync': {
            'objects': {'enabled': False, 'interval': 60},
            'templates': {'enabled': True, 'interval': 1440},
            'proxies': {'enabled': False, 'interval': 1440},
            'maintenance': {'enabled': False, 'interval': 15},
        },
        'trigger_dependencies': {'enabled': False},
    },
}
```

Пример отключает унаследованную исходящую синхронизацию узлов. Инвентаризация связанных устройств использует собственное задание. В меню «Коннектор Zabbix → Настройки синхронизации инвентарных данных» задаются включение, интервал запуска (по умолчанию 60 минут) и значения импорта по умолчанию. inventory_scheduler_interval_minutes задаёт частоту проверки расписания, а не частоту импорта. После изменения Python-конфигурации перезапустите веб-службу и все обработчики.

## NetBox Docker

Работайте в существующем каталоге Compose. Поместите wheel в plugins/. В Dockerfile-Connector сохраните точный текущий образ NetBox 4.7.x и установку остальных плагинов. Пример:

```dockerfile
FROM netboxcommunity/netbox:v4.7.6-5.1.2
COPY plugins/netbox_zabbix_connector-0.1.51-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.51-py3-none-any.whl
```

Добавьте в существующий Compose override, сохраняя порты, тома, окружение и прочие плагины. Веб-служба и обработчики используют один образ:

```yaml
services:
  netbox:
    image: netbox-with-zabbix-connector:0.1.51
    build:
      context: .
      dockerfile: Dockerfile-Connector
  netbox-worker:
    image: netbox-with-zabbix-connector:0.1.51
    build:
      context: .
      dockerfile: Dockerfile-Connector
```

Добавьте общую конфигурацию в configuration/plugins.py и выполните:

```bash
docker compose build netbox netbox-worker
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py check
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py migrate
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py collectstatic --no-input
docker compose up -d --no-deps netbox netbox-worker
docker compose logs --tail=100 netbox netbox-worker
```

Если статику раздаёт отдельный прокси, сохраните общий том и обновите файлы. При сборе статики на этапе сборки образа следуйте существующему процессу. Установите пакет во все образы обработчиков/планировщиков. Установка только в работающий контейнер не сохраняется при его замене.

## Debian с существующим venv

Примеры: NetBox /opt/netbox, venv /opt/netbox/venv, службы netbox и netbox-rq. Скорректируйте пути и имена. Поместите wheel в /opt/netbox/plugins/ и разрешите чтение пользователю службы:

```bash
sudo /opt/netbox/venv/bin/python -m pip install /opt/netbox/plugins/netbox_zabbix_connector-0.1.51-py3-none-any.whl
```

Если вместо pip используется uv:

```bash
sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.51-py3-none-any.whl
```

Добавьте конфигурацию в /opt/netbox/netbox/netbox/configuration.py. Добавьте постоянный абсолютный путь wheel в /opt/netbox/local_requirements.txt для переустановки при обновлении NetBox. Сохраните сам файл:

```bash
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl restart netbox netbox-rq
sudo systemctl status netbox netbox-rq --no-pager
sudo journalctl -u netbox-rq -n 100 --no-pager
```

## Zabbix и первая проверка

1. Создайте API-токен с чтением узлов, инвентарных данных и элементов. Для создания/изменения/удаления узлов нужны права записи на соответствующие группы и методы. Не храните токен в файлах выпуска.
2. В меню «Серверы» добавьте доступный веб-службе и worker URL API и токен. localhost в контейнере означает сам контейнер.
3. Импортируйте `../../zabbix_templates/combined-snmp-inventory-zabbix-7.0-v2.yaml` из комплекта в Zabbix 7.0. Прикрепите подходящие стандартные/Cisco, hardware и LAG-шаблоны, настройте SNMP и дождитесь актуальных JSON.
4. Включите автоматическую инвентаризацию Zabbix, заполните модель/производителя и серийный номер элементами данных или вручную. Свяжите тестовое устройство.
5. Временно задайте интервал запуска 1 минута. Дождитесь проверки планировщика, очереди, заданий устройства и соединений.
6. Проверьте сохранение имени, тип/производителя, serial, интерфейсы/IP/MAC, hardware, разъёмы и LAG. Повторите импорт: объекты должны использоваться повторно.
7. Кандидаты консольных/силовых разъёмов требуют физической проверки. FRU-модули/БП с моделью и производителем становятся модулями, прочее — инвентарными элементами. Неоднозначный LAG пропускается.
8. Проверьте массовые страницы и зависимые ICMP-связи, верните рабочий интервал. В персональных настройках NetBox выберите русский/украинский язык для проверки локализации.

## Обновление, удаление и диагностика

См. [обновление](upgrade.md). Выключите инвентаризацию и остановите обработчики перед удалением конфигурации/пакета. Удаление плагина не отменяет уже внесённые инвентарные изменения; для полного отката нужна резервная копия БД.

Если меню отсутствует — проверьте пакет и PLUGINS. Если задания не запускаются — очереди и журналы worker/планировщика. Если данных нет — разрешения, Latest data и нужный JSON. Пустой ответ SNMP не доказывает отсутствие оборудования.

Сопоставленные компоненты обновляются, а устаревшие управляемые записи удаляются только по здоровой заполненной таблице с достоверным покрытием и доступным включённым узлом. Отсутствующие/пустые/ошибочные/устаревшие данные сохраняют соответствующие записи. Ручные компоненты без принятия под управление и общие справочники не удаляются. Кабели не удаляются по исчезновению FDB/LLDP.
