# Оновлення до 0.1.47

[Посібник](user_manual.md) · [Встановлення](installation.md) · [English](../upgrade.md) · [Русский](../ru/upgrade.md)

Збірка призначена для NetBox 4.7.x. Оновіть вебслужбу, всі обробники й планувальники разом. Використовуйте доданий wheel; пакет не опубліковано в PyPI. Версія 0.1.47 додає український і російський інтерфейс відповідно до персональної мови NetBox та документацію. Додаткових міграцій після 0024 не потрібно. Каталоги .mo вже включено, gettext на робочому сервері для встановлення не потрібен.

## Перед оновленням

1. Вимкніть інвентаризацію в налаштуваннях плагіна, дочекайтеся завершення активних завдань, потім зупиніть обробники перед міграціями.
2. Збережіть PostgreSQL, конфігурацію, старий wheel/образ і номер версії. Для скасування міграцій та інвентарних змін потрібна резервна копія БД.
3. Розпакуйте комплект і виконайте `sha256sum -c SHA256SUMS`. Для залежностей потрібен інтернет або підготовлений каталог wheel.
4. Збережіть конфігурацію плагіна, токени й зв’язки. Не видаляйте таблиці плагіна. Відстеження об’єктів додано міграцією 0016, типові значення імпорту — 0024.

## Docker

Працюйте в наявному каталозі Compose. Скопіюйте новий wheel до plugins/ та оновіть його ім’я в Dockerfile, зберігши базовий образ NetBox та інші плагіни:

```dockerfile
COPY plugins/netbox_zabbix_connector-0.1.47-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.47-py3-none-any.whl
```

Задайте один новий образ для web і worker, збережіть томи й оточення. Якщо використовуєте приклад образу, змініть тег на netbox-with-zabbix-connector:0.1.47. Потім:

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

Обидві перевірки версії мають вивести 0.1.47. Оновіть додаткові worker/scheduler. Збережіть наявний процес публікації статики. Якщо використовуєте кілька реплік, відновіть їх кількість командою масштабування нижче.

## Debian venv

Скоригуйте шляхи й служби. Скопіюйте wheel до /opt/netbox/plugins/ та збережіть там:

```bash
sudo systemctl stop netbox-rq netbox
sudo /opt/netbox/venv/bin/python -m pip install --upgrade /opt/netbox/plugins/netbox_zabbix_connector-0.1.47-py3-none-any.whl
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl start netbox netbox-rq
/opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
sudo systemctl status netbox netbox-rq --no-pager
```

Якщо pip відсутній, використовуйте `sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.47-py3-none-any.whl`. У local_requirements.txt замініть старий шлях новим; не залишайте обидві версії.

## Після оновлення

Перевірте `manage.py showmigrations netbox_zabbix_connector` тим самим Python — міграції до 0024 включно. Якщо змінилися поля збирання, імпортуйте поточний YAML з оновленням елементів. Прикріплюйте відповідні шаблони, а не всі варіанти виробників. Дочекайтеся свіжих JSON. Увімкніть розклад і перевірте невелику групу двічі: повторний імпорт використовує наявні об’єкти, включно з підтримуваним перейменуванням за ifIndex.

Для перевірки перекладу змініть мову в персональних налаштуваннях NetBox, потім відкрийте меню, форму зв’язку, масові сторінки й налаштування інвентаризації. Назви шаблонів, пристроїв та технічні ідентифікатори залишаються початковими.

Кожна здорова заповнена таблиця незалежно оновлює й видаляє власні застарілі керовані записи. Порожні, відсутні, помилкові й застарілі дані зберігають їх. Спільна власність захищає записи іншого джерела. Конфлікт IP пропускається без перепризначення. Недоступний вузол не дозволяє видалення. Не можна відновити видалені об’єкти простим установленням старого wheel: зупиніть служби й відновіть БД, конфігурацію та образ із резервної копії.

## Parallel inventory workers

Батьківське завдання Zabbix Sync Linked Device Inventory додає завдання окремих пристроїв і залежне Zabbix Inventory Connection Discovery. Завершення батьківського не означає завершення імпорту. Дивіться ID дочірніх завдань та їхні журнали в загальному списку NetBox Jobs. Інвентарні зміни видно в журналі пристрою. Прогрес періодично зберігається; транзакція таблиці може затримати видимість.

Обробники слухають чергу low. Різні пристрої обробляються паралельно, один пристрій захищено advisory lock PostgreSQL. Пошук з’єднань чекає на всіх дітей, включно з помилковими, потім послідовно обробляє лише успішні знімки. Активне завдання з’єднань запобігає новому періодичному пакету. Блокування звільняється після завершення з’єднання БД.

Налаштування тайм-аутів у наявному записі PLUGINS_CONFIG:

```python
'inventory_device_timeout_seconds': 900,
'inventory_connections_timeout_seconds': 1800,
'inventory_api_timeout_seconds': 30,
```

Після зміни перезапустіть web та всі worker. Додані/активні завдання не скасовуються вимкненням розкладу. Не позначайте виконуване завдання помилковим, щоб обійти його блокування.

### Docker: два обробники

```bash
docker compose up -d --no-deps --scale netbox-worker=2 netbox-worker
docker compose ps
docker compose logs --tail=100 netbox-worker
```

Сервіс worker не повинен мати фіксованого container_name чи конфліктного опублікованого порту. Усі репліки використовують однакові БД, task Redis, конфігурацію та пакет, слухають high/default/low. Почніть із двох, оцініть пам’ять і навантаження Zabbix/PostgreSQL, потім за потреби збільште до чотирьох. Зберігайте кількість реплік під час розгортання.

### Debian: другий обробник

Скопіюйте наявний systemd unit netbox-rq до /etc/systemd/system/netbox-rq-2.service. Збережіть користувача/групу, оточення й робочий каталог. Перевірте ExecStart із тим самим venv та `manage.py rqworker high default low`. Якщо вказано --name, задайте унікальне ім’я. Потім:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now netbox-rq-2
sudo systemctl status netbox-rq netbox-rq-2 --no-pager
```

## Збирання даних після оновлення

Шаблони IF-MIB передають ifType, alias/опис, MTU, швидкість та адміністративний стан; використовуються також доступні net.if.*. Швидкість конвертується в кбіт/с, operational down не вимикає інтерфейс адміністративно. MAC використовують записи MACAddress NetBox 4.7. Після імпорту адреса основного опитування стає primary із пріоритетом SNMP → Agent → IPMI → JMX. Зайнятий IP, DNS-only і неоднозначний VRF зберігають попередній primary.

Для кабелів LACP імпортуйте обидва кінці, увімкніть LLDP на фізичних портах і читання LLDP-MIB; прикріпіть Standard SNMP LLDP Neighbors. Перевірте на RouterOS `/ip neighbor discovery-settings print` та `/ip neighbor print detail`, на Cisco — `show lldp neighbors detail`. Спільний MAC bond не доводить пари учасників. Логічні/неоднозначні/зайняті порти пропускаються, кабелі за зникненням спостереження не видаляються.

Для RouterOS bridge VLAN filtering використовуйте необов’язковий MikroTik Bridge VLAN Inventory by HTTP: GET-only REST через HTTPS з окремим обліковим записом лише читання. Макроси URL (кінець /rest), USER і секрет PASSWORD задаються на вузлі; плагін отримує лише JSON через Zabbix. Перевірте mikrotik.inventory.bridge-vlans.json та вже імпортовані імена інтерфейсів. Повні рядки замінюють членство, неповні зберігають невідоме; VLAN-визначення залишаються. LLDP розуміє фізичні описи bond1/ether5 та bridge1/bond1/ether5. Якщо є лише агрегат без учасника, потрібні справжні JSON і повідомлення пропуску для діагностики.
