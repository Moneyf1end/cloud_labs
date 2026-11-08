# Лабораторная работа №5
## Облачные базы данных. Amazon RDS

**Студент:** Mihailovschi Egor  
**Группа:** IA2404  
**Специальность:** Informatica Aplicata  
**Уровень:** продвинутый, задания 1–12  
**Репозиторий:** https://github.com/mihailovschi-cloud/timecapsule  
**Регион AWS:** Europe (Frankfurt), `eu-central-1`

## Цель работы

Разместить базу данных в Amazon RDS с ограниченным сетевым доступом, поработать с репликой для чтения, восстановить данные после ошибки и перенести базу приложения TimeCapsule с `db-server` в RDS с ночной остановкой для экономии.

# Часть 1. Базовый уровень

## Задание 1. Размещение и доступ к базе

Создана группа подсетей `lab5-db-subnets` в `timecapsule-dev-vpc` из двух приватных подсетей в разных зонах: `timecapsule-dev-private-a` (`10.7.10.0/24`, `eu-central-1a`) и `timecapsule-dev-private-b` (`10.7.11.0/24`, `eu-central-1b`).

Создана Security Group веб-сервера `lab5-web-sg` (без входящих правил), она добавлена к `timecapsule-dev-app` (второй группой, рядом с `timecapsule-dev-web-sg`). Создана Security Group базы `lab5-rds-sg`: единственное входящее правило — PostgreSQL, TCP 5432, источник — Security Group `lab5-web-sg` (`sg-0ddab52554ce7d97a`).

| Группа подсетей lab5-db-subnets | Входящее правило lab5-rds-sg |
|---|---|
| <img src="./lab5/1a.png" width="330"> | <img src="./lab5/1b.png" width="330"> |

**Почему для ограничения доступа удобнее использовать Security Group источника, а не его IP-адрес?** Адрес сервера может измениться (после замены инстанса, при новом запуске), и правило с IP придётся править вручную, а правило со ссылкой на группу работает для любого экземпляра, которому эта группа назначена, независимо от его адреса. Такое правило нельзя «забыть» открытым для чужого адреса: доступ получают только члены `lab5-web-sg`. **Зачем указывать две подсети, если учебная база будет работать в одной зоне?** Группа подсетей для RDS должна покрывать минимум две зоны доступности: из неё RDS выбирает зону для основного экземпляра, реплики и восстановленной копии (реплика в задании 4 создаётся в `eu-central-1b`), а при Multi-AZ резервный экземпляр размещается в другой зоне.

## Задание 2. Создание базы данных

Создан экземпляр `lab5-db` (RDS for PostgreSQL 18.3, `db.t4g.micro`, 2 vCPU / 1 GiB RAM, Single-AZ в `eu-central-1a`), хранилище gp3 20 GiB без автомасштабирования, шифрование включено (ключ `aws/rds`), мастер-пользователь `dbadmin`, начальная база `lab5`. База размещена в `timecapsule-dev-vpc`, группа подсетей `lab5-db-subnets`, публичный доступ выключен, Security Group `lab5-rds-sg`, включена защита от удаления (Deletion protection). Теги: `Name=lab5-db`, `Project=timecapsule`, `Environment=dev`, `Owner=Moneyfiend`, `Lab=lab5`.

> **Отклонение от задания.** Период хранения автоматических резервных копий поставлен в **1 день**, а не 7: на бесплатном плане AWS (Free plan) RDS отклоняет значение больше 1 с ошибкой «exceeds the maximum available to free tier customers». Переходить на платный план я не стал. Для задания 5 (восстановление на момент времени) этого достаточно, так как восстанавливаемся на несколько минут назад.

| Состояние и endpoint | Правила Security Group |
|---|---|
| <img src="./lab5/2a1.png" width="330"> | <img src="./lab5/2a3.png" width="330"> |

| Команды подключения (endpoint) | Конфигурация |
|---|---|
| <img src="./lab5/2a2.png" width="330"> | <img src="./lab5/2b1.png" width="330"> |

| Конфигурация (продолжение) | Резервные копии |
|---|---|
| <img src="./lab5/2b2.png" width="330"> | <img src="./lab5/2c.png" width="330"> |

На скрине резервных копий: Automated backups `Enabled (1 Day)`, Latest restore time `14:52`, окно бэкапа `01:40-02:10 UTC`, один автоматический снимок.

**Как убедиться, что база принимает подключения только с нужного сервера?** Три проверки. 1) Правило: во входящих `lab5-rds-sg` единственная запись, TCP 5432 с источником `lab5-web-sg`, и больше ничего. 2) Адрес: `Publicly accessible = No`, имя endpoint с самого сервера разрешается в приватный адрес `10.7.x.x`, из интернета до него маршрута нет. 3) Практика: `psql` с `timecapsule-dev-app` (он в `lab5-web-sg`) подключается, а `nc -zv -w5 <endpoint> 5432` с bastion (он не член группы) завершается таймаутом (результаты в задании 3).

**Почему выбрана зона `eu-central-1a`?** Сервер приложения `timecapsule-dev-app` расположен в `eu-central-1a`. Если база в той же зоне, запросы не пересекают границу зон: меньше задержка и нет платы за межзонный трафик. Реплика (задание 4) нужна в другой зоне (`eu-central-1b`), чтобы показать независимость от сбоя зоны.

**От чего защищает Deletion protection, а от чего нет?** Защита запрещает удаление самого экземпляра базы через консоль, CLI или API: `DeleteDBInstance` отклоняется, пока флаг не снят в `Modify`. Это страховка от случайного «Delete» (и от скрипта, удаляющего всё подряд). Она **не** защищает данные внутри базы: `DROP TABLE`, `DELETE` без `WHERE`, ошибочная миграция, повреждённые данные выполнятся как обычно (от этого спасают бэкапы и восстановление на момент времени). Не защищает она и от остановки экземпляра, и от удаления через снятие флага человеком с правами, и от потери аккаунта или региона.

## Задание 3. Подключение с app-server

Подключение выполнено с `timecapsule-dev-app` (`psql` 16.15, член `lab5-web-sg`). Пароль вводился вручную и в отчёт не попал.

```
$ getent hosts lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com
10.7.10.194     lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com

$ psql "host=lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com port=5432 dbname=lab5 user=dbadmin sslmode=require"
psql (16.15, server 18.3)
SSL connection (protocol: TLSv1.3, cipher: TLS_AES_256_GCM_SHA384, compression: off)

lab5=> SELECT version();
 PostgreSQL 18.3 on aarch64-unknown-linux-gnu, compiled by aarch64-unknown-linux-gnu-gcc (GCC) 12.4.0, 64-bit

lab5=> \conninfo
You are connected to database "lab5" as user "dbadmin" on host "lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com" (address "10.7.10.194") at port "5432".

lab5=> CREATE TABLE notes (id serial PRIMARY KEY, body text, created_at timestamptz DEFAULT now());
CREATE TABLE
lab5=> INSERT INTO notes(body) VALUES ('first'), ('second'), ('third');
INSERT 0 3
lab5=> SELECT * FROM notes;
 id |  body  |          created_at
----+--------+-------------------------------
  1 | first  | 2026-11-08 13:04:09.099903+00
  2 | second | 2026-11-08 13:04:09.099903+00
  3 | third  | 2026-11-08 13:04:09.099903+00
(3 rows)
```

Проверка того, что доступ есть только у сервера из `lab5-web-sg` (проверка порта 5432 средствами bash, потому что `nc` на машинах не установлен):

```
[app-server]$ timeout 5 bash -c 'echo > /dev/tcp/lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com/5432' && echo OPEN || echo "TIMEOUT/CLOSED"
OPEN

[bastion]$ timeout 5 bash -c 'echo > /dev/tcp/lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com/5432' && echo OPEN || echo "TIMEOUT/CLOSED"
TIMEOUT/CLOSED
```

Разрешение имени с моего ПК (вне VPC):

```
PS> nslookup lab5-db.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com
Address:  10.7.10.194
```

| Проверка с bastion (нет доступа) |
|---|
| <img src="./lab5/3b.png" width="340"> |

**Что показывает результат.** Имя endpoint разрешается публично, но в приватный адрес `10.7.10.194`, то есть база не имеет публичного IP. Порт открыт только для члена `lab5-web-sg` (`app-server`: OPEN), а bastion, находящийся в той же VPC и той же подсети с маршрутом до базы, получает таймаут: доступ определяет Security Group, а не сеть и не DNS. Соединение зашифровано (TLS 1.3).

## Задание 4. Реплика для чтения

Создана реплика `lab5-db-replica` (`db.t4g.micro`, `eu-central-1b`, не публичная, группа `lab5-rds-sg`, без защиты от удаления, теги те же с `Name=lab5-db-replica`). При первой попытке создания форма вернула ошибку «IAM role ARN value is invalid or does not include the required permissions for: ENHANCED_MONITORING»: реплика унаследовала включённый Enhanced Monitoring без роли. У основной базы он выключен, поэтому я отключил его и у реплики.

У реплики свой endpoint `lab5-db-replica.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com`, отличающийся от endpoint основной базы.

```
-- подключение с app-server к реплике
lab5=> SELECT pg_is_in_recovery();
 t
lab5=> SELECT * FROM notes;
 id |  body  
----+--------
  1 | first
  2 | second
  3 | third
(3 rows)
lab5=> INSERT INTO notes(body) VALUES ('on-replica');
ERROR:  cannot execute INSERT in a read-only transaction

-- подключение к основной базе
lab5=> INSERT INTO notes(body) VALUES ('fourth');
INSERT 0 1

-- снова реплика
lab5=> SELECT * FROM notes;
 id |  body  |          created_at
----+--------+-------------------------------
  1 | first  | 2026-11-08 13:04:09.099903+00
  2 | second | 2026-11-08 13:04:09.099903+00
  3 | third  | 2026-11-08 13:04:09.099903+00
  4 | fourth | 2026-11-08 13:33:28.24145+00
(4 rows)
```

| Реплика: зона, endpoint, доступ | Метрика ReplicaLag |
|---|---|
| <img src="./lab5/4b.png" width="330"> | <img src="./lab5/4c.png" width="330"> |

Список баз `lab5-db` (Primary) и `lab5-db-replica` (Replica), оба Available:

<img src="./lab5/4a.png" width="330">

**Что показывает результат.** `pg_is_in_recovery() = t` означает, что экземпляр работает как копия, принимающая изменения от основной базы. Запись на реплике запрещена (`read-only transaction`), чтение разрешено. Строка `fourth`, добавленная в основную базу, через короткое время появилась на реплике. Метрика ReplicaLag сразу после создания показывала 28–38 секунд и уменьшалась по мере догоняния: репликация асинхронная, и реплика отстаёт от основной базы на короткое, но ненулевое время.

**Чем реплика для чтения отличается от Multi-AZ и почему это не одно и то же?** Реплика для чтения предназначена для **разгрузки чтения** и копирования данных: у неё свой endpoint, она доступна для `SELECT`, репликация асинхронная (возможно отставание, как показал ReplicaLag), автоматического переключения приложения нет: при падении основной базы реплику надо повышать вручную (promote), а приложению сменить адрес. Multi-AZ создаёт **резервный экземпляр в другой зоне** с синхронной записью, который не обслуживает запросы чтения (в классическом варианте), и при сбое RDS **автоматически** переключает единый endpoint на резерв за 1–2 минуты без потери подтверждённых записей. То есть реплика даёт масштабирование чтения и копию данных, Multi-AZ даёт доступность. Ни то ни другое не заменяет резервных копий: ошибочный `DELETE` попадёт и на реплику, и на резервный экземпляр.

## Задание 5. Ошибочное удаление и восстановление

Перед «ошибкой» в основной базе было 4 строки. Время зафиксировано командой в `psql`:

```
lab5=> SELECT now() AT TIME ZONE 'UTC';
 2026-11-08 13:39:36.830531
lab5=> SELECT count(*) FROM notes;
 4
```

Через минуту-две выполнено ошибочное удаление:

```
lab5=> DELETE FROM notes;
DELETE 4
lab5=> SELECT count(*) FROM notes;
 0
```

Реплика реплицировала удаление: на ней `SELECT * FROM notes;` вернул `(0 rows)`. Реплика `lab5-db-replica` удалена без финального снимка и без сохранения автоматических бэкапов. После этого `Latest restore time` у `lab5-db` стал 15:45 (UTC+02:00), позже выбранной точки.

Восстановление: **Actions → Restore to point in time**, Custom date and time `2026/11/08 15:39:50` (UTC+2:00, то есть 13:39:50 UTC: после записи времени 13:39:36 UTC и до удаления), идентификатор `lab5-db-restore`, `db.t4g.micro`, один экземпляр, `lab5-db-subnets`, не публичная, `lab5-rds-sg`, без защиты от удаления, без Enhanced Monitoring, теги `Lab=lab5`.

```
-- восстановленная копия lab5-db-restore
lab5=> SELECT * FROM notes;
 id |  body  |          created_at
----+--------+-------------------------------
  1 | first  | 2026-11-08 13:04:09.099903+00
  2 | second | 2026-11-08 13:04:09.099903+00
  3 | third  | 2026-11-08 13:04:09.099903+00
  4 | fourth | 2026-11-08 13:33:28.24145+00
(4 rows)

-- исходная lab5-db
lab5=> SELECT count(*) FROM notes;
 0
```

| Latest restore time перед восстановлением | Список баз: `lab5-db-restore` создаётся |
|---|---|
| <img src="./lab5/5a.png" width="330"> | <img src="./lab5/5b.png" width="330"> |

| Копия `lab5-db-restore` стала Available | Её endpoint |
|---|---|
| <img src="./lab5/5c.png" width="330"> | <img src="./lab5/5d.png" width="330"> |

**Выводы.** Восстановление на момент времени **создаёт новый экземпляр** со своим endpoint (`lab5-db-restore...`), исходная `lab5-db` остаётся без изменений (`count = 0`), поэтому приложение нужно переключить на копию или перенести данные обратно. Копия вернула все 4 строки, то есть данные восстановлены на выбранный момент. Из-за ограничения бесплатного плана срок хранения бэкапов 1 день, но для восстановления на несколько минут назад этого достаточно. Реплика от такой ошибки не защитила: `DELETE` реплицировался за секунды, поэтому реплика даёт масштабирование чтения, а восстановление после ошибок дают бэкапы и PITR (RDS сохраняет журналы транзакций примерно каждые 5 минут, отсюда «Latest restore time» на несколько минут позади).

### Уборка после Части 1

Все ресурсы Части 1 удалены. Порядок: копия `lab5-db-restore` (без финального снимка и без сохранения бэкапов), затем у `lab5-db` снята защита от удаления и она удалена так же, затем группа подсетей `lab5-db-subnets`, `lab5-web-sg` отвязана от `timecapsule-dev-app` (при этом `timecapsule-dev-web-sg` осталась), удалены `lab5-rds-sg` и `lab5-web-sg`. Реплика была удалена раньше, в задании 5.

| Удаление баз | Баз не осталось |
|---|---|
| <img src="./lab5/5e.png" width="330"> | <img src="./lab5/5h.png" width="330"> |

| Нет групп подсетей `lab5` | Нет Security Groups `lab5` |
|---|---|
| <img src="./lab5/5g.png" width="330"> | <img src="./lab5/5f.png" width="330"> |

# Часть 2. Перенос базы приложения TimeCapsule в RDS

## Задание 6. База приложения

Для базы приложения создана отдельная группа подсетей `timecapsule-dev-db-subnets` (две приватные подсети `10.7.10.0/24` в `eu-central-1a` и `10.7.11.0/24` в `eu-central-1b`, созданные в ЛР3) и Security Group `timecapsule-dev-rds-sg` с единственным правилом: PostgreSQL, TCP 5432, источник `timecapsule-dev-web-sg` (группа `timecapsule-dev-app`). База `timecapsule-dev-rds`: PostgreSQL 16.15, `db.t4g.micro`, 20 GiB, шифрование включено, `eu-central-1a`, не публичная, Initial database name пустое, защита от удаления включена, бэкапы 1 день (ограничение бесплатного плана, как в Части 1). Теги: `Name`, `Project=timecapsule`, `Environment=dev`, `Owner=Moneyfiend`, `Lab=lab5`.

Версия 16 выбрана намеренно: на app-server установлен клиент `psql`/`pg_dump` 16.15, а `pg_dump` отказывается работать с сервером более новой версии. Наблюдение: шаблон формы выбрал тип хранилища gp2 (в Части 1 был gp3). На 20 GiB это не влияет ни на работу, ни на стоимость заметным образом, менять я не стал (после изменения хранилища RDS на несколько часов блокирует следующие правки хранилища).

| Группа подсетей | Правило `timecapsule-dev-rds-sg` |
|---|---|
| <img src="./lab5/6a.png" width="330"> | <img src="./lab5/6b.png" width="330"> |

| База Available | Connectivity & security |
|---|---|
| <img src="./lab5/6c.png" width="330"> | <img src="./lab5/6d2.png" width="330"> |

| Endpoint и сниппеты подключения | Конфигурация |
|---|---|
| <img src="./lab5/6d1.png" width="330"> | <img src="./lab5/6e.png" width="330"> |

<img src="./lab5/7j.png" width="220">

**Какие параметры базы приложения я выбрал бы иначе для рабочей системы с реальными пользователями? Почему?**
- **Multi-AZ** вместо одной зоны: при сбое зоны 1a RDS сам переключится на резерв в другой зоне за 1–2 минуты, а не оставит приложение без базы до ручного восстановления.
- **Не бёрстабельный класс** (`db.m`/`db.r`) вместо `db.t4g.micro` (1 GiB RAM, 2 vCPU с кредитами): под постоянной нагрузкой кредиты заканчиваются и производительность падает.
- **Хранилище gp3**, включённое автомасштабирование хранилища, при необходимости Provisioned IOPS: чтобы диск не заканчивался и скорость не зависела от размера.
- **Хранение бэкапов 7–35 дней** вместо 1 дня, а при удалении базы финальный снимок: тогда можно откатиться на момент до ошибки, обнаруженной через несколько дней.
- **Расширенный мониторинг и логи** (Enhanced Monitoring, экспорт логов в CloudWatch, оповещения на нехватку диска и на отставание), чтобы проблемы замечать до пользователей.
- **Без ночной остановки**: базу с реальными пользователями нельзя выключать, расписание из задания 7 нужно только для учебного стенда.
- **Управление секретами** через AWS Secrets Manager с ротацией паролей вместо пароля в `.env`, проверка сертификата сервера (`sslmode=verify-full`) вместо `require`, ключ шифрования управляемый нами (KMS CMK), окно обслуживания вне часов пик, отдельные группы параметров.
- Реплика для чтения при большой доле запросов `SELECT`, либо Aurora, если нужны более быстрое переключение и масштабирование.

## Задание 7. Ночная остановка базы

Остановленную базу AWS через 7 дней запускает сам, поэтому остановка выполняется расписанием EventBridge Scheduler.

1. **Политика `timecapsule-dev-rds-stop`:** одно разрешение `rds:StopDBInstance` на ресурс `arn:aws:rds:eu-central-1:<account>:db:timecapsule-dev-rds` (ARN одной базы, номер аккаунта на скринах закрыт).
2. **Роль `timecapsule-dev-scheduler-role`:** к ней присоединена только эта политика. Доверие (trust policy): только `scheduler.amazonaws.com` может её принять (действие `sts:AssumeRole`). Пункт EventBridge Scheduler в списке сценариев создания роли в консоли не нашёлся (был только `EventBridge - API destinations`), поэтому использована Custom trust policy с этим же содержимым.
3. **Расписание `timecapsule-dev-rds-nightly-stop`:** Cron-based, часовой пояс `Europe/Chisinau`, Flexible time window Off, цель Amazon RDS → `StopDBInstance`, вход `{"DbInstanceIdentifier": "timecapsule-dev-rds"}`, роль `timecapsule-dev-scheduler-role`.

| Политика | Роль: разрешения |
|---|---|
| <img src="./lab5/7a.png" width="330"> | <img src="./lab5/7b.png" width="330"> |

| Роль: доверие | Расписание |
|---|---|
| <img src="./lab5/7c.png" width="330"> | <img src="./lab5/7d.png" width="330"> |

| Тестовое время (17:10) | Цель расписания |
|---|---|
| <img src="./lab5/7e.png" width="330"> | <img src="./lab5/7f.png" width="330"> |

**Проверка.** Для проверки я поставил `cron(10 17 * * ? *)` (через ~6 минут после создания в 17:04). В 17:10 расписание сработало само: база перешла в `Stopping`, затем в `Stopped`. Истории запусков у расписания нет, поэтому результат виден только по состоянию базы.

| Stopping | Stopped |
|---|---|
| <img src="./lab5/7g.png" width="330"> | <img src="./lab5/7h.png" width="330"> |

На вкладке Logs & events событие `DB instance stopped` (17:14), затем `DB instance started` (17:26) после ручного запуска:

<img src="./lab5/7l.png" width="330">

После проверки выражение заменено на боевое `cron(0 23 * * ? *)` (каждый день в 23:00 по Кишинёву, ближайшие запуски в 23:00), а база запущена снова (Actions → Start, статус Available).

| Боевое расписание в 23:00 | База запущена снова |
|---|---|
| <img src="./lab5/7i.png" width="330"> | <img src="./lab5/7k.png" width="330"> |

**Зачем расписанию своя роль, если я и сам могу остановить базу?** Расписание выполняется не от моего имени: у сервиса Scheduler нет моих прав и не должно быть, ключи доступа в расписание класть нельзя. Поэтому действие выполняется от имени роли: Scheduler получает её временные учётные данные (`sts:AssumeRole`), и это разрешено только ему (`scheduler.amazonaws.com` в доверии роли). Права расписания можно отозвать или изменить, не трогая мой пользователь `cloudstudent`, а в журнале видно, что действие выполнила именно роль. **Почему роль может остановить только одну базу?** Политика разрешает единственное действие `rds:StopDBInstance` и только для ARN базы `timecapsule-dev-rds` (принцип наименьших привилегий). Если расписание ошибочно настроят или роль скомпрометируют, она не сможет остановить другие базы, а также удалить, изменить или прочитать данные базы.

## Задание 8. Пользователь и база данных

Подключение к новой базе выполнено с `timecapsule-dev-app` под `dbadmin` к служебной базе `postgres` (пароли вводились вручную, пароль приложения взят из `DB_PASSWORD` в `.env` и в отчёт не попал):

```
$ psql "host=timecapsule-dev-rds.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com port=5432 dbname=postgres user=dbadmin sslmode=require"
psql (16.15)
SSL connection (protocol: TLSv1.3, cipher: TLS_AES_256_GCM_SHA384, compression: off)

postgres=> CREATE USER timecapsule;
CREATE ROLE
postgres=> \password timecapsule
Enter new password for user "timecapsule":
Enter it again:
postgres=> GRANT timecapsule TO dbadmin;
GRANT ROLE
postgres=> CREATE DATABASE timecapsule OWNER timecapsule;
CREATE DATABASE
postgres=> \l
    Name     |    Owner    | Encoding | Locale Provider |   Collate   |    Ctype
-------------+-------------+----------+-----------------+-------------+-------------
 postgres    | dbadmin     | UTF8     | libc            | en_US.UTF-8 | en_US.UTF-8
 rdsadmin    | rdsadmin    | UTF8     | libc            | en_US.UTF-8 | en_US.UTF-8
 template0   | rdsadmin    | UTF8     | libc            | en_US.UTF-8 | en_US.UTF-8
 template1   | dbadmin     | UTF8     | libc            | en_US.UTF-8 | en_US.UTF-8
 timecapsule | timecapsule | UTF8     | libc            | en_US.UTF-8 | en_US.UTF-8
(5 rows)
```

Пользователь `timecapsule` создан без пароля в команде (`\password` спрашивает его интерактивно и не пишет в историю `psql`). `GRANT timecapsule TO dbadmin` нужен, потому что `dbadmin` в RDS не суперпользователь и может назначить владельцем базы только роль, в которую входит сам. База `timecapsule` принадлежит пользователю `timecapsule`.

**Почему приложению нужен отдельный пользователь, а не `dbadmin`?** `dbadmin` главный пользователь экземпляра: он может создавать и удалять базы и роли, менять чужие права, читать любые данные. Если приложение работает под ним, то любая уязвимость в коде (например, SQL-инъекция) или утечка `.env` даёт злоумышленнику контроль над всем экземпляром, а не над одной базой. Пользователь `timecapsule` владеет только базой `timecapsule`, поэтому ущерб ограничен ею (принцип наименьших привилегий). Кроме того, пароль администратора и пароль приложения можно менять независимо, а в журналах видно, какие запросы выполнило приложение.

## Задание 9. Перенос данных

Приложение с момента выгрузки не открывалось. Выгрузка и загрузка выполнены на `timecapsule-dev-app`, пароль вводился вручную. Первая попытка `pg_dump` завершилась `password authentication failed` из-за опечатки в пароле, вторая прошла.

```
-- старая база (db.timecapsule.internal, db-server)
$ psql -h db.timecapsule.internal -U timecapsule -d timecapsule -c "SELECT (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM capsules) AS capsules;"
 users | capsules
-------+----------
     2 |        8

$ pg_dump -h db.timecapsule.internal -U timecapsule -d timecapsule --no-owner --no-privileges -f timecapsule.sql
$ ls -l timecapsule.sql
-rw-r--r--. 1 ec2-user ec2-user 9323 Nov  8 15:48 timecapsule.sql

-- загрузка в RDS
$ psql "host=timecapsule-dev-rds.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com port=5432 dbname=timecapsule user=timecapsule sslmode=require" -f timecapsule.sql
SET ... CREATE TABLE ... CREATE SEQUENCE ... COPY 8 ... COPY 15 ... COPY 2 ... CREATE INDEX ... ALTER TABLE
(ошибок нет)

-- RDS
 users | capsules
-------+----------
     2 |        8

-- удаление выгрузки (в ней хеши паролей пользователей)
$ rm timecapsule.sql
$ ls timecapsule.sql
ls: cannot access 'timecapsule.sql': No such file or directory
```

Числа строк в `users` и `capsules` в старой базе и в RDS совпали (2 и 8), в загрузке `COPY 8`, `COPY 15`, `COPY 2` (по таблицам). Параметры `--no-owner --no-privileges` убрали из выгрузки смену владельцев и прав, поэтому владельцем всех таблиц в RDS стал `timecapsule`.

## Задание 10. Переключение приложения

Старая запись A `db` в приватной зоне `timecapsule.internal` (указывала на `db-server`, `10.7.10.59`) удалена, сразу создана запись CNAME `db` на endpoint RDS (`timecapsule-dev-rds.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com`, TTL 60 секунд). `DB_HOST=db.timecapsule.internal` в `.env` не менялся. Шифрование соединения включилось само (PHP-драйвер PostgreSQL использует SSL по умолчанию, а RDS for PostgreSQL 16 принимает только зашифрованные соединения). После переключения выполнен `sudo systemctl reload php-fpm`.

```
$ getent hosts db.timecapsule.internal
10.7.10.86      timecapsule-dev-rds.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com db.timecapsule.internal

$ dig +short db.timecapsule.internal
timecapsule-dev-rds.c9oowoo6ed8p.eu-central-1.rds.amazonaws.com.
10.7.10.86

$ curl http://3.76.54.120/health
{"status":"ok","db":"ok","hostname":"ip-10-7-0-71.eu-central-1.compute.internal"}
```

После создания новой капсулы в приложении число строк в таблице `capsules` в RDS выросло с 8 до 9:

```
$ psql "host=timecapsule-dev-rds... dbname=timecapsule user=timecapsule sslmode=require" -c "SELECT count(*) FROM capsules;"
 count
-------
     9
```

| Запись CNAME `db` в зоне | Сервер остановлен, сайт работает |
|---|---|
| <img src="./lab5/10a.png" width="330"> | <img src="./lab5/10c.png" width="330"> |

| `db-server` Stopped | `db-server` Terminated |
|---|---|
| <img src="./lab5/10b.png" width="330"> | <img src="./lab5/10d.png" width="330"> |

Сначала `db-server` остановлен и проверено, что приложение (список капсул, `/health`) работает без него, затем сервер удалён (Terminated).

**Почему не пришлось менять `DB_HOST`?** Приложение обращается к базе по имени `db.timecapsule.internal`, а не по IP. Имя живёт в приватной зоне Route 53, и достаточно было поменять, на что оно указывает (с записи A на `db-server` на CNAME на endpoint RDS). Конфигурация приложения при этом осталась прежней. **Какие обязанности из ЛР3 перешли к AWS, а какие остались за мной?** К AWS перешли: установка и обновление PostgreSQL и ОС сервера базы, автоматические резервные копии и восстановление на момент времени, мониторинг, замена сломанного оборудования, шифрование диска, перезапуск при сбоях. За мной остались: сетевой доступ (подсети, Security Group), пользователи и права внутри базы (`CREATE USER`, пароли), схема и данные (таблицы, миграции, перенос), выбор параметров (класс, размер, срок хранения бэкапов), запросы и производительность приложения, расходы (включая остановку на ночь) и проверка, что приложение умеет переживать перезапуск базы.

## Задание 11. Обслуживание базы

На app-server запущен цикл `while true; do date +%T; curl -s -m 3 http://localhost/health; echo; sleep 2; done` (время на сервере в UTC, в консоли UTC+02:00), после чего выполнена перезагрузка базы (Actions → Reboot):

```
16:02:09  {"status":"ok","db":"ok", ...}
16:02:11  {"status":"error","db":"error","hint":"Cannot connect to the database. Check DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD.", ...}
16:02:13  {"status":"error","db":"error", ...}
16:02:15  {"status":"error","db":"error", ...}
16:02:17  {"status":"error","db":"error", ...}
16:02:19  {"status":"error","db":"error", ...}
16:02:21  {"status":"ok","db":"ok", ...}
```

База была недоступна около 10 секунд (с 16:02:11 до 16:02:19 UTC), затем приложение само вернулось к `ok`: перезапускать PHP не потребовалось, новое подключение создаётся при каждом запросе. Во вкладке Logs & events за это время записаны `DB instance shutdown` и `DB instance restarted` (18:02 UTC+02:00), ранее там же `DB instance stopped` (17:14, расписание) и `DB instance started` (17:26).

Затем база остановлена (Actions → Stop temporarily): пока она `Stopping`/`Stopped`, сайт отвечает страницей `500 Something went wrong: Cannot connect to the database`. После запуска (Actions → Start, статус Available) сайт снова показывает капсулы, `/health` возвращает `"db":"ok"`, а `dig +short db.timecapsule.internal` даёт ту же цепочку `timecapsule-dev-rds.c9oowoo6ed8p... → 10.7.10.86`: адрес и endpoint не изменились.

| Logs & events: перезагрузка | Остановка базы |
|---|---|
| <img src="./lab5/11a.png" width="330"> | <img src="./lab5/11b.png" width="330"> |

| Сайт при остановленной базе | База запущена снова |
|---|---|
| <img src="./lab5/11c.png" width="330"> | <img src="./lab5/11e.png" width="330"> |

| Сайт после запуска | CloudTrail: StopDBInstance |
|---|---|
| <img src="./lab5/11d.png" width="330"> | <img src="./lab5/11f.png" width="330"> |

В CloudTrail два события `StopDBInstance`: 17:10:25 (имя пользователя в виде идентификатора сессии, то есть действие выполнила роль `timecapsule-dev-scheduler-role` от имени расписания) и 18:03:28 (пользователь `cloudstudent`, ручная остановка из консоли).

**Что показывал `/health` во время перезагрузки?** Сначала `{"status":"ok","db":"ok"}`, на ~10 секунд (пока база перезапускалась) `{"status":"error","db":"error","hint":"Cannot connect to the database..."}`, затем снова `ok`. **Изменился ли endpoint после остановки и запуска?** Нет: имя endpoint и приватный адрес (`10.7.10.86`) остались прежними, поэтому запись CNAME `db` менять не нужно. **Какую ошибку получает расписание, если база уже остановлена?** Вызов `StopDBInstance` для базы не в состоянии `available` отклоняется RDS ошибкой `InvalidDBInstanceState` (экземпляр не в допустимом состоянии), расписание фиксирует неудачный вызов и по настройкам повторяет попытки, база при этом остаётся остановленной и ничего не ломается. Этот случай я не воспроизводил, ответ основан на документации RDS.

## Задание 12. Архитектура и решение

Схема из ЛР4 обновлена по образцу рисунка 5.1: `db-server` убран, в приватной подсети `eu-central-1a` показана база Amazon RDS `timecapsule-dev-rds` в группе подсетей `timecapsule-dev-db-subnets`, Security Group базы пропускает 5432 только из `timecapsule-dev-web-sg`, запись Route 53 `db` теперь CNAME на endpoint RDS, а расписание EventBridge Scheduler каждый вечер останавливает базу.

<img src="./lab5/architecture_lab5.png" width="700">

Решение о размещении базы записано в [`docs/adr/0004-database-hosting.md`](https://github.com/mihailovschi-cloud/timecapsule/blob/main/docs/adr/0004-database-hosting.md): сравнены PostgreSQL на EC2, RDS Single-AZ, RDS Multi-AZ и Aurora; выбран RDS Single-AZ. В разделе «Последствия» описаны частота резервных копий и допустимая потеря данных, стоимость и поведение после 7 дней остановки, поиск базы приложением и последствия отказа зоны `eu-central-1a`.

## Ответы на контрольные вопросы

**Как проходит запрос от браузера до базы? Какие проверки проходит соединение на каждом шаге?** Браузер отправляет HTTP на Elastic IP `3.76.54.120`, порт 80. Трафик попадает в Internet Gateway, затем на `timecapsule-dev-app`, где Security Group `timecapsule-dev-web-sg` пропускает только 80 (и SSH из My IP). Nginx передаёт запрос PHP-FPM, приложение обращается к `db.timecapsule.internal`: имя разрешается в приватной зоне Route 53 (только внутри VPC) через CNAME в endpoint RDS и далее в приватный адрес `10.7.10.86`. Соединение идёт по приватной сети (в таблице маршрутов приватной подсети только `local`) на порт 5432 и проходит Security Group `timecapsule-dev-rds-sg`: правило допускает только источник `timecapsule-dev-web-sg`. Затем идёт шифрование TLS и проверка пользователя `timecapsule` по паролю; он имеет права только на базу `timecapsule`.

**Чем репликация отличается от резервного копирования?** Репликация постоянно копирует изменения на другой экземпляр, чтобы разгрузить чтение или быстро переключиться, но она копирует и ошибки: в задании 5 `DELETE FROM notes` за секунды очистил и реплику. Резервная копия хранит прошлые состояния данных (снимок плюс журнал транзакций), и по ней можно вернуться на момент до ошибки, что мы и сделали восстановлением на момент времени. Реплика защищает от отказа оборудования, копия от человеческой ошибки.

**Как пережить отказ зоны `eu-central-1a` и сколько это будет стоить?** Сейчас и база, и сервер приложения находятся в `eu-central-1a`, поэтому при её отказе недоступно всё. Вручную: восстановить базу из копии (Restore to point in time) в подсети зоны 1b, поднять сервер приложения в 1b и перенаправить CNAME `db` на новый endpoint (около 20-30 минут, потеря не больше нескольких минут данных, дополнительных постоянных расходов нет). Автоматически: Multi-AZ (резерв в другой зоне, переключение за 1-2 минуты, цена экземпляра и хранилища примерно вдвое выше, то есть порядка 25-30 USD вместо 13-14 USD за три месяца) плюс второй сервер приложения в 1b и балансировщик, который тоже стоит денег.

**Как вы решили проблему автоматического запуска базы через 7 дней?** Остановленную RDS AWS запускает сам через 7 дней, и тогда она работала бы и оплачивалась круглосуточно. Расписание EventBridge Scheduler `timecapsule-dev-rds-nightly-stop` (`cron(0 23 * * ? *)`, Europe/Chisinau) каждый вечер вызывает `StopDBInstance` от имени роли `timecapsule-dev-scheduler-role` с политикой только на эту базу, так что даже забытая база не проработает больше суток. Проверено: расписание остановило базу в тестовое время (17:10, событие `StopDBInstance` в CloudTrail от роли), затем выражение заменено на боевое.

## Завершение работы

- Базовый уровень: ресурсов с префиксом `lab5-` не осталось (базы `lab5-db`, `lab5-db-replica`, `lab5-db-restore`, группа подсетей `lab5-db-subnets`, группы безопасности `lab5-rds-sg` и `lab5-web-sg` удалены, скрины в конце Части 1).
- Продвинутый уровень: база приложения `timecapsule-dev-rds` остановлена, остальные ресурсы Части 2 (группа подсетей, Security Group, политика, роль, расписание, запись Route 53) оставлены до конца курса. `db-server` удалён.

<!-- END -->
