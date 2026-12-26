# Встановлення й перевірка — 0.1.49

[Посібник](user_manual.md) · [Оновлення](upgrade.md) · [English](../installation.md) · [Русский](../ru/installation.md)

Це приватна тестова збірка для NetBox 4.7.x, не опублікована в PyPI. Використовуйте доданий wheel або архів вихідного коду й підтримувану NetBox версію Python. Потрібні PostgreSQL, Redis та робочий обробник NetBox. Перевірено на NetBox 4.7.6 / Zabbix 7.0.32. Перед установленням збережіть базу й конфігурацію. Збережіть інші плагіни та їхні налаштування.

## Спільна конфігурація

Додайте плагін до PLUGINS і налаштування до PLUGINS_CONFIG:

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

Приклад вимикає успадковану вихідну синхронізацію вузлів. Інвентаризація пов’язаних пристроїв використовує власне завдання. У меню «Конектор Zabbix → Налаштування синхронізації інвентарних даних» задаються ввімкнення, інтервал запуску (типово 60 хвилин) і типові значення імпорту. inventory_scheduler_interval_minutes задає частоту перевірки розкладу, а не частоту імпорту. Після зміни Python-конфігурації перезапустіть вебслужбу й усі обробники.

## NetBox Docker

Працюйте в наявному каталозі Compose. Помістіть wheel до plugins/. У Dockerfile-Connector збережіть точний поточний образ NetBox 4.7.x та встановлення інших плагінів. Приклад:

```dockerfile
FROM netboxcommunity/netbox:v4.7.6-5.1.2
COPY plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.49-py3-none-any.whl
```

Додайте до наявного Compose override, зберігаючи порти, томи, оточення й інші плагіни. Вебслужба й обробники використовують один образ:

```yaml
services:
  netbox:
    image: netbox-with-zabbix-connector:0.1.49
    build:
      context: .
      dockerfile: Dockerfile-Connector
  netbox-worker:
    image: netbox-with-zabbix-connector:0.1.49
    build:
      context: .
      dockerfile: Dockerfile-Connector
```

Додайте спільну конфігурацію до configuration/plugins.py та виконайте:

```bash
docker compose build netbox netbox-worker
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py check
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py migrate
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py collectstatic --no-input
docker compose up -d --no-deps netbox netbox-worker
docker compose logs --tail=100 netbox netbox-worker
```

Якщо статику роздає окремий проксі, збережіть спільний том та оновіть файли. Якщо статикою керує збирання образу, дотримуйтеся наявного процесу. Установіть пакет в усі образи обробників/планувальників. Установлення лише в робочий контейнер не зберігається після його заміни.

## Debian із наявним venv

Приклади: NetBox /opt/netbox, venv /opt/netbox/venv, служби netbox і netbox-rq. Скоригуйте шляхи й назви. Помістіть wheel до /opt/netbox/plugins/ та дозвольте читання користувачу служби:

```bash
sudo /opt/netbox/venv/bin/python -m pip install /opt/netbox/plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl
```

Якщо замість pip використовується uv:

```bash
sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.49-py3-none-any.whl
```

Додайте конфігурацію до /opt/netbox/netbox/netbox/configuration.py. Додайте постійний абсолютний шлях wheel до /opt/netbox/local_requirements.txt для перевстановлення під час оновлення NetBox. Збережіть сам файл:

```bash
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl restart netbox netbox-rq
sudo systemctl status netbox netbox-rq --no-pager
sudo journalctl -u netbox-rq -n 100 --no-pager
```

## Zabbix і перша перевірка

1. Створіть API-токен із читанням вузлів, інвентарних даних та елементів. Для створення/зміни/видалення вузлів потрібні права запису на відповідні групи й методи. Не зберігайте токен у файлах випуску.
2. У меню «Сервери» додайте доступний вебслужбі та worker URL API й токен. localhost у контейнері означає сам контейнер.
3. Імпортуйте `../../zabbix_templates/combined-snmp-inventory-zabbix-7.0-v2.yaml` із комплекту до Zabbix 7.0. Прикріпіть відповідні стандартні/Cisco, hardware та LAG-шаблони, налаштуйте SNMP і дочекайтеся актуальних JSON.
4. Увімкніть автоматичну інвентаризацію Zabbix, заповніть модель/виробника та серійний номер елементами даних або вручну. Пов’яжіть тестовий пристрій.
5. Тимчасово задайте інтервал запуску 1 хвилина. Дочекайтеся перевірки планувальника, черги, завдань пристрою й з’єднань.
6. Перевірте збереження імені, тип/виробника, serial, інтерфейси/IP/MAC, hardware, роз’єми та LAG. Повторіть імпорт: об’єкти мають використовуватися повторно.
7. Можливі консольні/силові роз’єми потребують фізичної перевірки. FRU-модулі/БЖ із моделлю та виробником стають модулями, решта — інвентарними елементами. Неоднозначний LAG пропускається.
8. Перевірте масові сторінки й залежні ICMP-зв’язки, поверніть робочий інтервал. У персональних налаштуваннях NetBox виберіть українську/російську мову для перевірки локалізації.

## Оновлення, видалення й діагностика

Див. [оновлення](upgrade.md). Вимкніть інвентаризацію та зупиніть обробники перед видаленням конфігурації/пакета. Видалення плагіна не скасовує вже внесених інвентарних змін; для повного відновлення потрібна резервна копія БД.

Якщо меню відсутнє — перевірте пакет і PLUGINS. Якщо завдання не запускаються — черги й журнали worker/планувальника. Якщо даних немає — дозволи, Latest data й потрібний JSON. Порожня відповідь SNMP не доводить відсутності обладнання.

Зіставлені компоненти оновлюються, а застарілі керовані записи видаляються лише за здоровою заповненою таблицею з достовірним покриттям і доступним увімкненим вузлом. Відсутні/порожні/помилкові/застарілі дані зберігають відповідні записи. Ручні компоненти без прийняття під керування та спільні довідники не видаляються. Кабелі не видаляються за зникненням FDB/LLDP.
