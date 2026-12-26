# Обновление до 0.1.49

[Руководство](user_manual.md) · [Установка](installation.md) · [English](../upgrade.md) · [Українська](../uk/upgrade.md)

Сборка предназначена для NetBox 4.7.x. Обновите веб-службу, все обработчики и планировщики вместе. Используйте прилагаемый wheel; пакет не опубликован в PyPI. Версия 0.1.49 добавляет русский и украинский интерфейс, следующий персональному языку NetBox, и документацию. Дополнительных миграций после 0025 не требуется. Каталоги .mo уже включены, gettext на рабочем сервере для установки не нужен.

## Перед обновлением

1. Выключите инвентаризацию в настройках плагина, дождитесь завершения активных заданий, затем остановите обработчики перед миграциями.
2. Сохраните PostgreSQL, конфигурацию, старый wheel/образ и номер версии. Для отмены миграций и инвентарных изменений нужна резервная копия БД.
3. Распакуйте комплект и выполните `sha256sum -c SHA256SUMS`. Для зависимостей нужен интернет или подготовленный каталог wheel.
4. Сохраните конфигурацию плагина, токены и связи. Не удаляйте таблицы плагина. Отслеживание объектов добавлено миграцией 0016, значения импорта — 0025.

## Docker

Работайте в существующем каталоге Compose. Скопируйте новый wheel в plugins/ и обновите его имя в Dockerfile, сохранив базовый образ NetBox и остальные плагины:

```dockerfile
COPY plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.49-py3-none-any.whl
```

Укажите один новый образ для web и worker, сохраните тома и окружение. При использовании примера образа измените тег на netbox-with-zabbix-connector:0.1.49. Затем:

```bash
docker compose build netbox netbox-worker
docker compose stop netbox-worker netbox
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py check
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py migrate
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py collectstatic --no-input
docker compose up -d --no-deps netbox netbox-worker
docker compose exec netbox /opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
docker compose exec netbox-worker /opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
docker compose logs --tail=100 netbox netbox-worker
```

Обе проверки версии должны вывести 0.1.49. Обновите дополнительные worker/scheduler. Сохраните существующий процесс публикации статики. Если используете несколько реплик, восстановите их число командой масштабирования ниже.

## Debian venv

Скорректируйте пути и службы. Скопируйте wheel в /opt/netbox/plugins/ и сохраните там:

```bash
sudo systemctl stop netbox-rq netbox
sudo /opt/netbox/venv/bin/python -m pip install --upgrade /opt/netbox/plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl start netbox netbox-rq
/opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
sudo systemctl status netbox netbox-rq --no-pager
```

Если pip отсутствует, используйте `sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl`. В local_requirements.txt замените старый путь новым; не оставляйте обе версии.

## После обновления

Проверьте `manage.py showmigrations netbox_zabbix_connector` тем же Python — миграции по 0025 включительно. При изменении полей сбора импортируйте текущий YAML с обновлением элементов. Прикрепляйте подходящие шаблоны, а не все варианты производителей. Дождитесь свежих JSON. Включите расписание и проверьте небольшую группу дважды: повторный импорт использует существующие объекты, включая поддерживаемое переименование по ifIndex.

Для проверки перевода измените язык в персональных настройках NetBox, затем откройте меню, форму связи, массовые страницы и настройки инвентаризации. Имена шаблонов, устройств и технические идентификаторы остаются исходными.

Каждая здоровая заполненная таблица независимо обновляет и удаляет собственные устаревшие управляемые записи. Пустые, отсутствующие, ошибочные и устаревшие данные сохраняют их. Общая собственность защищает записи другого источника. Конфликт IP пропускается без переназначения. Недоступный узел не разрешает удаление. Нельзя откатить удалённые объекты простой установкой старого wheel: остановите службы и восстановите БД, конфигурацию и образ из резервной копии.

## Parallel inventory workers

Родительское задание Zabbix Sync Linked Device Inventory ставит задания отдельных устройств и зависимое Zabbix Inventory Connection Discovery. Завершение родителя не означает завершение импорта. Смотрите ID дочерних заданий и их журналы в общем списке NetBox Jobs. Данные инвентаризации и изменения видны в журнале устройства. Прогресс периодически сохраняется; транзакция таблицы может задержать видимость.

Обработчики слушают очередь low. Разные устройства обрабатываются параллельно, одно устройство защищено advisory lock PostgreSQL. Поиск соединений ждёт всех детей, включая ошибочных, затем последовательно обрабатывает только успешные снимки. Активное задание соединений предотвращает новый периодический пакет. Блокировка освобождается при завершении соединения БД.

Настройки тайм-аутов в существующей записи PLUGINS_CONFIG:

```python
'inventory_device_timeout_seconds': 900,
'inventory_connections_timeout_seconds': 1800,
'inventory_api_timeout_seconds': 30,
```

После изменения перезапустите web и все worker. Поставленные/активные задания не отменяются выключением расписания. Не отмечайте выполняющееся задание ошибочным, чтобы обойти его блокировку.

### Docker: два обработчика

```bash
docker compose up -d --no-deps --scale netbox-worker=2 netbox-worker
docker compose ps
docker compose logs --tail=100 netbox-worker
```

Сервис worker не должен иметь фиксированный container_name или конфликтующий опубликованный порт. Все реплики используют одинаковые БД, task Redis, конфигурацию и пакет, слушают high/default/low. Начните с двух, оцените память и нагрузку Zabbix/PostgreSQL, затем при необходимости увеличьте до четырёх. Сохраняйте число реплик при развёртывании.

### Debian: второй обработчик

Скопируйте существующий systemd unit netbox-rq в /etc/systemd/system/netbox-rq-2.service. Сохраните пользователя/группу, окружение и рабочий каталог. Проверьте ExecStart с тем же venv и `manage.py rqworker high default low`. Если указан --name, задайте уникальное имя. Затем:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now netbox-rq-2
sudo systemctl status netbox-rq netbox-rq-2 --no-pager
```

## Сбор данных после обновления

Шаблоны IF-MIB передают ifType, alias/описание, MTU, скорость и административное состояние; используются также доступные net.if.*. Скорость конвертируется в кбит/с, operational down не выключает интерфейс административно. MAC используют записи MACAddress NetBox 4.7. После импорта адрес основного опроса становится primary с приоритетом SNMP → Agent → IPMI → JMX. Занятый IP, DNS-only и неоднозначный VRF сохраняют прежний primary.

Для кабелей LACP импортируйте оба конца, включите LLDP на физических портах и чтение LLDP-MIB; прикрепите Standard SNMP LLDP Neighbors. Проверьте на RouterOS `/ip neighbor discovery-settings print` и `/ip neighbor print detail`, на Cisco — `show lldp neighbors detail`. Общий MAC bond не доказывает пары участников. Логические/неоднозначные/занятые порты пропускаются, кабели по исчезновению наблюдения не удаляются.

Для RouterOS bridge VLAN filtering используйте необязательный MikroTik Bridge VLAN Inventory by HTTP: GET-only REST через HTTPS с отдельной учётной записью только чтения. Макросы URL (конец /rest), USER и секрет PASSWORD задаются на узле; плагин получает только JSON через Zabbix. Проверьте mikrotik.inventory.bridge-vlans.json и уже импортированные имена интерфейсов. Полные строки заменяют членство, неполные сохраняют неизвестное; VLAN-определения остаются. LLDP понимает физические описания bond1/ether5 и bridge1/bond1/ether5. Если есть только агрегат без участника, нужны реальные JSON и сообщения пропуска для диагностики.
