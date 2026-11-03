# Лабораторная работа №4
## Облачные хранилища. Amazon S3

**Студент:** Mihailovschi Egor  
**Группа:** IA2404  
**Специальность:** Informatica Aplicata  
**Уровень:** продвинутый, задания 1–14  
**Репозиторий:** https://github.com/mihailovschi-cloud/timecapsule  
**Регион AWS:** Europe (Frankfurt), `eu-central-1`  
**Бакет:** `timecapsule-dev-uploads-moneyfiend`

## Цель работы

Научиться хранить файлы в Amazon S3 и управлять ими (консоль и CLI), защищать данные версионированием, ограничивать рост хранилища правилами жизненного цикла, управлять доступом с помощью политик и перенести вложения приложения TimeCapsule с диска сервера в S3.

# Часть 1. Базовый уровень

## Задание 1. Бакет и объекты в консоли

Создан бакет `timecapsule-dev-uploads-moneyfiend` (General purpose, ACLs disabled, Block all public access, шифрование SSE-S3, версионирование выключено, обязательные теги). В нём созданы папки `uploads/` и `backups/`; в `uploads/` загружены картинка и PDF, в `backups/` текстовый файл.

<img src="./lab4/1b.png" alt="Бакет с папками uploads и backups" width="380">

Свойства картинки: ключ `uploads/photo.png`, ETag и Object URL.

<img src="./lab4/1a.png" alt="Свойства photo.png" width="380">

**Какой ключ у картинки?** `uploads/photo.png`. **Почему Object URL не открывается, хотя я владелец бакета?** Адрес в браузере открывается анонимно, без подписи запроса моими учётными данными, а бакет и объект приватные (включён Block Public Access, публичных политик и ACL нет), поэтому S3 возвращает `AccessDenied`. **Что создала кнопка Create folder?** Папок в S3 нет: хранилище плоское, а «папка» — это префикс в ключе. Кнопка создала пустой объект нулевого размера с ключом `uploads/`, который консоль показывает как папку.

## Задание 2. Объекты из командной строки

Из CloudShell загружены файлы командами `aws s3 cp` и `aws s3 sync`, содержимое бакета просмотрено тремя способами.

```text
$ aws s3 ls s3://$BUCKET
                           PRE backups/
                           PRE uploads/
$ aws s3 ls s3://$BUCKET/uploads/
                           PRE 2026/
2026-11-03 20:37:35          0 
2026-11-03 20:38:57       1372 document.pdf
2026-11-03 20:38:57       8850 photo.png
2026-11-03 20:44:07         18 photo.txt
$ aws s3 ls s3://$BUCKET --recursive
2026-11-03 20:39:55          0 backups/
2026-11-03 20:40:08         28 backups/backup.txt
2026-11-03 20:37:35          0 uploads/
2026-11-03 20:44:08         17 uploads/2026/10/report-2.txt
2026-11-03 20:44:08         15 uploads/2026/10/report.txt
2026-11-03 20:38:57       1372 uploads/document.pdf
2026-11-03 20:38:57       8850 uploads/photo.png
2026-11-03 20:44:07         18 uploads/photo.txt
```

Метаданные картинки и `report.txt` (`head-object`):

```text
$ aws s3api head-object --bucket $BUCKET --key uploads/photo.png
{ "ContentLength": 8850, "ETag": "\"b0054977f71520bbce56b0a8a6d84077\"",
  "ContentType": "image/png", "ServerSideEncryption": "AES256", "Metadata": {} }
$ aws s3api head-object --bucket $BUCKET --key uploads/2026/10/report.txt
{ "ContentLength": 15, "ETag": "\"b226e1a3649a6073b10d77b8cc66d8f5\"",
  "ContentType": "text/plain", "ServerSideEncryption": "AES256", "Metadata": {} }
```

Объект `uploads/photo.txt` скачан (`cat` вывел `photo placeholder`), `uploads/2026/10/report-2.txt` удалён.

**Почему первая команда `ls` показывает `PRE uploads/` и `PRE backups/`, а третья полные ключи?** Без `--recursive` команда группирует ключи по разделителю `/` и показывает только первый уровень как общие префиксы (`PRE`), «заходя» в них по одному. С `--recursive` разделитель не используется, и выводится плоский список всех ключей с полными путями. **Какой `Content-Type` получил `report.txt`, хотя я его не указывал?** `text/plain`: AWS CLI определяет тип по расширению файла `.txt` при загрузке.

## Задание 3. Политика бакета: только HTTPS

Добавлена политика бакета, запрещающая любые действия, если запрос пришёл не по HTTPS:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyInsecureTransport",
      "Effect": "Deny",
      "Principal": "*",
      "Action": "s3:*",
      "Resource": [
        "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend",
        "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend/*"
      ],
      "Condition": { "Bool": { "aws:SecureTransport": "false" } }
    }
  ]
}
```

Проверка в CloudShell: запрос по HTTPS проходит, запрос по `http://` отклоняется.

```text
$ aws s3 ls s3://$BUCKET/uploads/
                           PRE 2026/
2026-11-03 20:37:35          0 
2026-11-03 20:38:57       1372 document.pdf
2026-11-03 20:38:57       8850 photo.png
2026-11-03 20:44:07         18 photo.txt
$ aws s3 ls s3://$BUCKET/uploads/ --endpoint-url http://s3.eu-central-1.amazonaws.com
aws: [ERROR]: An error occurred (AccessDenied) when calling the ListObjectsV2 operation: User: arn:aws:iam::836064768401:user/cloudstudent is not authorized to perform: s3:ListBucket on resource: "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend" with an explicit deny in a resource-based policy
```

**Почему вторая команда получает `AccessDenied`, хотя у меня права администратора?** В политике бакета стоит явный запрет (`Deny`), а явный запрет в AWS всегда сильнее любых разрешений, в том числе `AdministratorAccess`; запрос по `http://` даёт `aws:SecureTransport = false`, и условие запрета срабатывает. **Почему Block Public Access не помешал сохранить политику с `"Principal": "*"`?** Block Public Access блокирует политики, которые *открывают* доступ публике. Политика с `Effect: Deny` ничего не разрешает, а только ограничивает, поэтому публичной не считается.

## Задание 4. Версионирование

Включено версионирование бакета (`Properties` → `Bucket Versioning` → `Enable`). Файл `uploads/notes.txt` загружен дважды: сначала с текстом `v1`, затем `v2`, так что у него две версии. Затем файл удалён обычным `Delete` (при выключенном `Show versions`): объект исчез из списка, но в истории появился `Delete marker`.

![Маркер удаления и две версии notes.txt](./lab4/4a.png)

Затем маркер удаления удалён (`permanently delete`), и файл вернулся (текущая версия v2). После этого окончательно удалена версия v2, и текущей снова стала v1 (откат).

![После отката: остаётся только версия v1](./lab4/4b.png)

**Чем «удалить объект» отличается от «удалить версию»?** Обычное удаление при включённом версионировании ничего не стирает: S3 лишь добавляет поверх объекта `Delete marker`, а все версии остаются на месте, поэтому удаление можно отменить, удалив сам маркер. Удаление конкретной версии (по `Version ID`) стирает её окончательно и необратимо. Именно так я откатился к v1: удалил более новую версию v2.

**Что остаётся после обычного удаления и сколько это стоит?** Остаются все версии файла, и за каждую из них S3 берёт плату за хранение как за отдельный объект. Размер `Delete marker` равен 0 B, он почти ничего не стоит. Поэтому для версионированного бакета нужно правило жизненного цикла (lifecycle) для старых версий (задание 5).

## Задание 5. Lifecycle-правило

Создано правило `timecapsule-dev-noncurrent` (область действия: весь бакет, статус `Enabled`):

| Действие | Параметр |
|---|---|
| Перевод неактуальных версий в Standard-IA | через 30 дней |
| Окончательное удаление неактуальных версий | через 90 дней |
| Удаление незавершённых multipart-загрузок | через 7 дней |

Для текущих версий объектов правил нет: актуальные файлы остаются в Standard и не удаляются.

![Правило жизненного цикла timecapsule-dev-noncurrent](./lab4/5.png)

**Зачем правило только для неактуальных версий?** Версионирование копит старые версии, и без правила они хранятся (и оплачиваются) вечно. Правило переводит их в более дешёвый класс через 30 дней и удаляет через 90, а текущие файлы капсул не затрагивает. **Зачем чистить незавершённые multipart-загрузки?** Недогруженные части невидимы в списке объектов, но тарифицируются, поэтому их удаляют через 7 дней.

## Задание 6. Presigned URL

**Консоль.** Для `uploads/photo.png` создана ссылка через `Object actions` → `Share with a presigned URL` (срок 5 минут). Открытая в браузере, она показывает картинку, хотя сам объект остаётся закрытым:

![Картинка по presigned URL](./lab4/6a.png)

**CloudShell.** Ссылка создана командой `aws s3 presign` (срок 60 секунд), затем проверены три случая (подпись в выводе обрезана):

```text
$ URL=$(aws s3 presign s3://$BUCKET/uploads/photo.png --expires-in 60)
$ curl -s -o /dev/null -w "%{http_code}\n" "$URL"
200
$ curl -s "${URL/photo.png/document.pdf}"          # подмена ключа
<Error><Code>SignatureDoesNotMatch</Code><Message>The request signature we calculated does not match the signature you provided. Check your key and signing method.</Message>...
$ curl -s -o /dev/null -w "%{http_code}\n" "https://$BUCKET.s3.eu-central-1.amazonaws.com/uploads/photo.png"   # без подписи
403
$ URL=$(aws s3 presign s3://$BUCKET/uploads/photo.png --expires-in 5); sleep 8; curl -s "$URL"   # после истечения
<Error><Code>AccessDenied</Code><Message>Request has expired</Message><X-Amz-Expires>5</X-Amz-Expires><Expires>2026-11-03T21:12:18Z</Expires><ServerTime>2026-11-03T21:12:21Z</ServerTime>...
```

| Запрос | Результат | Причина |
|---|---|---|
| Исходная ссылка | `200` | подпись верна, срок не вышел |
| Другой ключ (`document.pdf`) с той же подписью | `SignatureDoesNotMatch` | подпись считается от пути, менять его нельзя |
| Адрес объекта без подписи | `403` | объект приватный (Block Public Access) |
| Ссылка после `X-Amz-Expires` | `AccessDenied: Request has expired` | срок действия истёк |

**Что делает presigned URL и где его подводные камни?** Ссылка содержит права того, кто её создал, на один конкретный объект и ограниченное время: получатель скачивает файл без своих учётных данных. Подписанные параметры (путь, срок, метод) изменить нельзя, иначе подпись не совпадёт. Ссылку может использовать любой, у кого она есть, пока не истёк срок, поэтому срок делают коротким, а саму ссылку не пишут в логи и не хранят. Права по ссылке не шире прав создателя: если у его роли отберут доступ, ссылка тоже перестанет работать.

CloudShell после проверок очищен (`rm -rf ~/lab4`), в отчёт и репозиторий попали только обрезанные значения без подписей.

# Часть 2. Продвинутый уровень

## Задание 7. IAM-политика `timecapsule-dev-app-s3`

Создана customer managed политика с минимальными правами для приложения: только префикс `uploads/`, без `s3:*` и без `Resource: "*"`.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListUploadsPrefix",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend",
      "Condition": { "StringLike": { "s3:prefix": ["uploads/*", "uploads/"] } }
    },
    {
      "Sid": "ObjectsInUploads",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend/uploads/*"
    }
  ]
}
```

![Политика timecapsule-dev-app-s3 (JSON)](./lab4/7.png)

`s3:ListBucket` относится к самому бакету (ARN без `/*`), поэтому ограничение по префиксу задаётся условием `s3:prefix`; операции с объектами относятся к ключам (`.../uploads/*`).

## Задание 8. Проверка прав через тестовую роль

Создана роль `timecapsule-dev-s3-tester` (доверие: этот аккаунт, права: только `timecapsule-dev-app-s3`, пять обязательных тегов). Пользователь `cloudstudent` — администратор, поэтому для проверки политики роль взята через `aws sts assume-role` в CloudShell.

![Роль timecapsule-dev-s3-tester](./lab4/8a.png)

```text
$ aws sts get-caller-identity
{
    "UserId": "AROA4FKKX6GI3NWLNXNLP:lab4",
    "Account": "836064768401",
    "Arn": "arn:aws:sts::836064768401:assumed-role/timecapsule-dev-s3-tester/lab4"
}
```

Колонка «Ожидаю» заполнена до выполнения команд. Все десять результатов совпали с ожиданием.

| № | Команда | Ожидаю | Получил | Какое правило сработало |
|---|---|---|---|---|
| 1 | `aws s3 cp test.txt s3://$BUCKET/uploads/test.txt` | разрешено | `upload: ./test.txt to .../uploads/test.txt` | разрешение в политике приложения (`PutObject` на `uploads/*`) |
| 2 | `aws s3 ls s3://$BUCKET/uploads/` | разрешено | список объектов `uploads/` | разрешение (`ListBucket`, `s3:prefix=uploads/`) |
| 3 | `aws s3 ls s3://$BUCKET` | AccessDenied | `AccessDenied`, `s3:ListBucket` | неявный запрет: префикса нет, условие политики не выполняется |
| 4 | `aws s3 cp s3://$BUCKET/uploads/photo.txt -` | разрешено | `photo placeholder` | разрешение (`GetObject` на `uploads/*`) |
| 5 | `aws s3 ls s3://$BUCKET/backups/` | AccessDenied | `AccessDenied`, `s3:ListBucket` | неявный запрет: префикс `backups/` вне условия |
| 6 | `aws s3 cp test.txt s3://$BUCKET/backups/test.txt` | AccessDenied | `upload failed ... AccessDenied`, `s3:PutObject` | неявный запрет: `PutObject` разрешён только для `uploads/*` |
| 7 | `aws s3api list-object-versions --bucket $BUCKET --prefix uploads/` | AccessDenied | `AccessDenied`, `s3:ListBucketVersions` | неявный запрет: такого действия в политике нет |
| 8 | `aws s3api delete-object ... --version-id <VersionId>` | AccessDenied | `AccessDenied`, `s3:DeleteObjectVersion` | неявный запрет: в политике только `DeleteObject`, но не `DeleteObjectVersion` |
| 9 | `aws s3 rm s3://$BUCKET/uploads/test.txt` | разрешено | `delete: s3://.../uploads/test.txt` | разрешение (`DeleteObject`), но создаёт только маркер удаления |
| 10 | `aws s3 ls s3://$BUCKET/uploads/ --endpoint-url http://...` | AccessDenied | `AccessDenied ... with an explicit deny in a resource-based policy` | явный запрет в политике бакета (`aws:SecureTransport = false`) |

Команда 7 (`list-object-versions`) отклонена, поэтому `Version ID` для команды 8 взят из консоли S3 с включённым `Show versions`.

После команды 9 в консоли (под администратором) видно маркер удаления и версию `test.txt`:

![test.txt: маркер удаления и версия после команды 9](./lab4/8b.png)

После проверок выполнен `unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN`, права администратора возвращены.

**Чем политика доверия роли отличается от политики прав?** Политика доверия (trust policy) отвечает на вопрос «кто может взять эту роль»: в ней указан принципал (здесь — этот аккаунт) и действие `sts:AssumeRole`. Политика прав (permissions policy) отвечает на вопрос «что можно делать, уже взяв роль»: здесь это `timecapsule-dev-app-s3`. Без доверия роль не получить, без прав роль ничего не может.

**Что на самом деле произошло с `test.txt` после команды 9 и можно ли его восстановить?** Файл не стёрт: версионирование включено, поэтому `DeleteObject` без `VersionId` лишь добавил поверх него `Delete marker`, а версия с содержимым (12 B) осталась на месте. Восстановить можно: достаточно окончательно удалить маркер удаления (это делает администратор, потому что у роли нет `s3:DeleteObjectVersion`), и `test.txt` снова станет текущим.

**Сможет ли злоумышленник с учётными данными приложения уничтожить файлы пользователей без возможности восстановления?** Нет. У приложения нет `s3:DeleteObjectVersion`, поэтому окончательно стереть версию оно не может (команда 8). Максимум, что можно сделать: поставить маркеры удаления или перезаписать файлы новыми версиями, но старые версии останутся и восстановятся. Права ограничены префиксом `uploads/`, `backups/` недоступен (команды 5 и 6), а изменить политику бакета, версионирование или lifecycle-правило роль не может.

**А если бы в политике было `s3:*`?** Тогда злоумышленник мог бы окончательно удалять версии (`DeleteObjectVersion`), отключить версионирование, изменить политику бакета и lifecycle-правила, в том числе убрать защиту `aws:SecureTransport`, читать и удалять `backups/` и при желании удалить весь бакет. Восстановление стало бы невозможным, поэтому для приложения даны только четыре нужных действия на нужном префиксе.

## Задание 9. Роль сервера

Создана роль `timecapsule-dev-app-role`: тип доверия **AWS service / EC2**, права только `timecapsule-dev-app-s3`, пять обязательных тегов. Роль привязана к `timecapsule-dev-app` (EC2 → Actions → Security → Modify IAM role) без перезапуска.

![Роль timecapsule-dev-app-role: доверие ec2.amazonaws.com](./lab4/9a.png)

Проверка на app-server (`ssh app`):

```text
$ aws sts get-caller-identity
{
    "UserId": "AROA4FKKX6GIRDI6O5KQR:i-0f0ae8a601530d5ae",
    "Account": "836064768401",
    "Arn": "arn:aws:sts::836064768401:assumed-role/timecapsule-dev-app-role/i-0f0ae8a601530d5ae"
}
$ aws s3 ls s3://$BUCKET/uploads/
                           PRE 2026/
2026-11-03 20:37:35          0
2026-11-03 20:38:57       1372 document.pdf
2026-11-03 20:49:13          2 notes.txt
2026-11-03 20:38:57       8850 photo.png
2026-11-03 20:44:07         18 photo.txt
$ aws s3 ls s3://$BUCKET/backups/
aws: [ERROR]: An error occurred (AccessDenied) when calling the ListObjectsV2 operation: User: arn:aws:sts::836064768401:assumed-role/timecapsule-dev-app-role/i-0f0ae8a601530d5ae is not authorized to perform: s3:ListBucket on resource: "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend" because no identity-based policy allows the s3:ListBucket action
```

**Где AWS CLI на сервере взял учётные данные, если я не выполнял `aws configure` и `assume-role`?** Роль привязана к инстансу через instance profile, и CLI (как и SDK) в цепочке поиска учётных данных обращается к сервису метаданных инстанса (IMDS, `169.254.169.254`). Тот сам выдаёт временные ключи роли (`AccessKeyId`, `SecretAccessKey`, `SessionToken`) и регулярно их обновляет, поэтому на диске ничего не хранится. В `Arn` виден идентификатор инстанса `i-0f0ae8a601530d5ae` как имя сессии.

**Чем политика доверия этой роли отличается от тестовой?** У тестовой роли доверие выдано аккаунту (`Principal: AWS`, т.е. роль может взять любой его пользователь с правом `sts:AssumeRole`), поэтому её берут вручную командой `assume-role`. У роли сервера доверие выдано сервису EC2 (`Principal: Service = ec2.amazonaws.com`), и роль может получить только запущенный инстанс, к которому она привязана. Политика прав у обеих одинаковая.

**Почему такие учётные данные безопаснее ключа доступа в файле `.env`?** Ключ в `.env` долгоживущий: если файл или репозиторий утекут, им можно пользоваться откуда угодно, пока ключ вручную не отозвали. Временные ключи роли действуют несколько часов, обновляются автоматически, нигде не хранятся в файлах и привязаны к инстансу, а в репозиторий (он публичный) попасть просто нечему.

## Задание 10. Перенос существующих файлов

Приложение на сервере лежит в `/var/www/timecapsule`, вложения в `storage/uploads`. На момент переноса там не было ни одного настоящего вложения, только служебный `.gitkeep`, поэтому для демонстрации создан тестовый файл `sync-demo.txt`, а `.gitkeep` исключён (`--exclude`). Синхронизация выполнена с `sudo`, потому что файлы принадлежат пользователю `apache`.

```text
$ echo "migrated from local disk" | sudo tee storage/uploads/sync-demo.txt
$ sudo aws s3 sync storage/uploads s3://$BUCKET/uploads/ --exclude ".gitkeep" --dryrun
(dryrun) upload: storage/uploads/sync-demo.txt to s3://timecapsule-dev-uploads-moneyfiend/uploads/sync-demo.txt
$ sudo aws s3 sync storage/uploads s3://$BUCKET/uploads/ --exclude ".gitkeep"
upload: storage/uploads/sync-demo.txt to s3://timecapsule-dev-uploads-moneyfiend/uploads/sync-demo.txt
$ sudo aws s3 sync storage/uploads s3://$BUCKET/uploads/ --exclude ".gitkeep" --dryrun
$                                   # пустой вывод: всё уже в бакете
$ aws s3api head-object --bucket $BUCKET --key uploads/sync-demo.txt --query ContentType
"text/plain"
```

Повторный `--dryrun` пуст, значит, все файлы уже в бакете. `Content-Type` выставлен по расширению файла (`text/plain`).

**Хватило ли для `aws s3 sync` прав политики приложения? Какие из разрешённых действий использовала команда?** Хватило. `sync` использовала `s3:ListBucket` (получить список объектов в `uploads/` и сравнить с локальной папкой, поэтому повторный запуск ничего не копирует) и `s3:PutObject` (загрузить недостающие файлы). `GetObject` и `DeleteObject` при загрузке не нужны. Эту особенность мы используем в задании 13: приложению `s3:ListBucket` не нужен.

## Задание 11. Модуль хранения на S3

Изменения в репозитории: [коммит `e96d0d9`](https://github.com/mihailovschi-cloud/timecapsule/commit/e96d0d9). Composer на ПК не установлен, поэтому `composer require aws/aws-sdk-php` выполнен на app-server во временной копии (`~/tc-tmp`, только `composer.json` и `composer.lock`), а два изменённых файла скопированы в репозиторий через `scp` и закоммичены (`aws/aws-sdk-php 3.402.5`).

Изменены 5 файлов: `composer.json`, `composer.lock`, `.env.example`, `views/layout.php` и модуль `src/storage.php` (остальное приложение не менялось, потому что оно обращалось к файлам только через три функции).

| Функция | Что делает | Вызов SDK |
|---|---|---|
| `storage_save()` | загружает файл под ключом `uploads/<случайное имя>`, `ContentType` берёт из `mime_content_type()`, возвращает случайное имя, как раньше | `putObject` (`SourceFile`) |
| `storage_delete()` | удаляет объект `uploads/<имя>` | `deleteObject` |
| `storage_stream()` | не отдаёт файл, а делает 302-редирект на подписанный URL на 5 минут; тип содержимого и способ показа (`inline`/`attachment`) с исходным именем зашиты в ссылку | `getCommand('GetObject', ...)`, `createPresignedRequest` |

```php
$client = new Aws\S3\S3Client(['region' => config('AWS_REGION', 'eu-central-1'), 'version' => 'latest']);
...
$command = $client->getCommand('GetObject', [
    'Bucket' => s3_bucket(), 'Key' => s3_key($storedName),
    'ResponseContentType' => $mime,
    'ResponseContentDisposition' => sprintf('%s; filename="%s"; filename*=UTF-8\'\'%s', $disposition, $asciiName, rawurlencode($downloadName)),
]);
$url = (string) $client->createPresignedRequest($command, '+5 minutes')->getUri();
header('Location: ' . $url, true, 302);
```

Проверка прав пользователя на капсулу осталась в приложении и выполняется до вызова `storage_stream()`: S3 о пользователях приложения ничего не знает. Имя вложения в базе осталось прежним, поэтому старые капсулы работают с объектами, перенесёнными в задании 10. В подвале страницы надпись `local disk (...)` заменена на `S3 (<имя бакета>)`.

В `.env.example` вместо `UPLOAD_DIR` добавлены настройки (ключей доступа нет, SDK берёт временные учётные данные роли сервера):

```text
S3_BUCKET=timecapsule-dev-uploads-moneyfiend
AWS_REGION=eu-central-1
```

## Задание 12. Деплой и проверка

Новая версия выпущена по ADR-0001 (вариант A): `git push` в GitHub, затем на сервере `git pull`, `composer install --no-dev --optimize-autoloader`, `php bin/init-db.php`, `sudo systemctl reload php-fpm`. В `/var/www/timecapsule/.env` добавлены `S3_BUCKET` и `AWS_REGION` (ключей доступа в файле нет, проверено `grep -c`, результат 0).

**Подвал страницы** теперь показывает, что файлы хранятся в S3:

![Подвал: Files: S3 (timecapsule-dev-uploads-moneyfiend)](./lab4/12a.png)

**Новые объекты.** Создано две капсулы (картинка `photo.png` и PDF `document.pdf`) со временем открытия через несколько минут. В бакете появились объекты со случайными именами под `uploads/`, `Content-Type` выставлен правильно:

```text
== 27b2fc0c60aa4ec438ccb9bfeec78419.png
image/png       8850
== c23f57e0b84efbd1f2a4fa07c3878b3f.pdf
application/pdf 1372
```

**Подписанный URL.** После открытия капсулы картинка в новой вкладке загружается с адреса `timecapsule-dev-uploads-moneyfiend.s3.eu-central-1.amazonaws.com/uploads/...` с параметрами `X-Amz-*` (адресная строка обрезана, подпись не публикуется):

![Картинка по подписанному URL](./lab4/12b.png)

PDF скачивается под исходным именем (в списке загрузок `document (1).pdf`: суффикс `(1)` добавил браузер, потому что `document.pdf` в «Загрузках» уже был; Chrome при этом попросил подтвердить скачивание, так как сайт работает по `http`):

![Скачанный PDF](./lab4/12c.png)

**Старые капсулы.** В ЛР2 вложения в капсулы на этом сервере не загружались (единственная старая капсула без файла, в `storage/uploads` был только `.gitkeep`), поэтому проверить «старую» капсулу с вложением нельзя. Совместимость обеспечена архитектурой: в базе хранится только случайное имя файла, а ключ в S3 строится как `uploads/<имя>`, именно так, как `aws s3 sync` в задании 10 переносит файлы со старого диска.

**Срок ссылки.** Адрес картинки из адресной строки через 5 минут возвращает ошибку S3:

![Ответ S3 на просроченную ссылку](./lab4/12d.png)

```text
<Error><Code>AccessDenied</Code><Message>Request has expired</Message>
<X-Amz-Expires>300</X-Amz-Expires><Expires>2026-11-03T21:13:33Z</Expires>
<ServerTime>2026-11-03T22:11:35Z</ServerTime>...</Error>
```

**Удаление.** После удаления капсулы с PDF в консоли (`Show versions`) над версией объекта появился маркер удаления, сама версия осталась:

![Маркер удаления над версией PDF](./lab4/12e.png)

**Почему ссылку, которую пользователь переслал другу, не нужно специально отзывать?** Она сама перестаёт работать через 5 минут (`X-Amz-Expires=300`): подпись включает срок действия, и S3 после него отвечает `Request has expired`. Пересланная ссылка даёт доступ к одному файлу на короткое время, а новую можно получить только через приложение, которое снова проверит права пользователя.

**Что осталось в бакете после удаления капсулы и когда это исчезнет окончательно?** Осталась версия объекта (1.3 KB) и маркер удаления (0 B): при включённом версионировании `DeleteObject` ничего не стирает. Версия станет неактуальной в момент создания маркера, затем lifecycle-правило `timecapsule-dev-noncurrent` переведёт её в Standard-IA через 30 дней и окончательно удалит через 90 дней. Сам маркер удаления размером 0 B останется в списке версий: моё правило не включает очистку «expired object delete markers», так что при необходимости её нужно добавить.

## Задание 13. Сервер без состояния

**Без локальных файлов.** На app-server папка с вложениями перемещена (`sudo mv storage/uploads ~/uploads-backup`, после этого в `storage` осталась только `sessions`). Старая капсула с картинкой открывается, новая капсула с вложением создаётся и показывается, поэтому копия удалена (`sudo rm -rf ~/uploads-backup`).

Старая капсула после перемещения папки:

![Старая капсула с картинкой](./lab4/13a.png)

Новая капсула с вложением после перемещения папки:

![Новая капсула с картинкой](./lab4/13b.png)

**Меньше прав.** Создана новая версия политики `timecapsule-dev-app-s3` без правила `s3:ListBucket` (осталось только `GetObject`, `PutObject`, `DeleteObject` на `uploads/*`), она назначена версией по умолчанию:

![Версии политики](./lab4/13c.png)

После этого приложение продолжает работать: новая капсула с вложением создана (объект `uploads/bab0cf11....png` появился в 00:25) и открывается:

![Капсула с вложением после удаления ListBucket](./lab4/13d.png)

```text
# app-server, роль timecapsule-dev-app-role
$ aws s3 ls s3://$BUCKET/uploads/
aws: [ERROR]: An error occurred (AccessDenied) when calling the ListObjectsV2 operation: User: arn:aws:sts::836064768401:assumed-role/timecapsule-dev-app-role/i-0f0ae8a601530d5ae is not authorized to perform: s3:ListBucket on resource: "arn:aws:s3:::timecapsule-dev-uploads-moneyfiend" because no identity-based policy allows the s3:ListBucket action
$ aws s3 cp s3://$BUCKET/uploads/no-such-file.txt -
download failed: s3://timecapsule-dev-uploads-moneyfiend/uploads/no-such-file.txt to - An error occurred (403) when calling the HeadObject operation: Forbidden

# CloudShell, пользователь cloudstudent
$ aws sts get-caller-identity --query Arn --output text
arn:aws:iam::836064768401:user/cloudstudent
$ aws s3 cp s3://$BUCKET/uploads/no-such-file.txt -
download failed: s3://timecapsule-dev-uploads-moneyfiend/uploads/no-such-file.txt to - An error occurred (404) when calling the HeadObject operation: Not Found
```

**Почему S3 ответил по-разному, хотя объекта нет в обоих случаях?** Для администратора S3 ответил `404 Not Found`: у него есть право `s3:ListBucket`, и S3 честно сообщает, что такого ключа нет. У сервера этого права теперь нет, и S3 отвечает `403 Forbidden`, не раскрывая, существует ли ключ. **Зачем так сделано?** Чтобы тот, кто может только читать известные объекты, не мог перебором имён выяснять, какие файлы лежат в бакете: ответ «нет» и «нельзя» для него одинаков. Для нас это ещё одно подтверждение, что приложению список объектов не нужен.

**Что нужно сделать, чтобы заменить app-server новым сервером без потери данных?** Данные в сервере не хранятся: вложения лежат в S3, база в PostgreSQL на db-server, код в GitHub. Достаточно запустить новый инстанс, привязать ему ту же роль `timecapsule-dev-app-role`, развернуть код (`git pull`, `composer install`), создать `.env` с `S3_BUCKET`, `AWS_REGION` и настройками базы и перезапустить PHP-FPM. Исключение — сессии пользователей: они лежат в `storage/sessions` на самом сервере, поэтому при замене пользователям придётся войти заново (для нескольких серверов сессии нужно вынести в общее хранилище).

## Задание 14. Архитектура и решение

Схема из ЛР3 дополнена: бакет S3 вне VPC (внутри региона), с именем и префиксом `uploads/`; IAM-роль `timecapsule-dev-app-role`, связанная с app-server; две стрелки: запросы приложения к S3 (`PutObject`, `DeleteObject`) и скачивание вложений браузером по подписанному URL.

![Рисунок 4.1. Архитектура TimeCapsule с хранением вложений в S3](./lab4/architecture_lab4.png)

Решение записано в [ADR-0003](https://github.com/mihailovschi-cloud/timecapsule/blob/main/docs/adr/0003-attachment-storage.md) (`docs/adr/0003-attachment-storage.md`): сравнены диск EBS, общая файловая система EFS и бакет S3; выбран S3. В разделе «Последствия» описано, как пользователь получает файл (302 на подписанный URL, срок 5 минут), что защищает от случайного удаления (версионирование и отсутствие `s3:DeleteObjectVersion`), что ограничивает стоимость (lifecycle-правило) и что изменится при нескольких серверах и балансировщике.

## Ответы на контрольные вопросы

**Как проходит запрос на скачивание вложения: от нажатия ссылки до получения файла? Где проверяются права пользователя приложения, а где права роли?** Браузер запрашивает у приложения страницу вложения (`/capsules/{id}/file`). Приложение проверяет сессию пользователя, владельца капсулы и то, что капсула открыта (права пользователя проверяет приложение, S3 о пользователях ничего не знает). Затем оно подписывает ссылку `GetObject` временными ключами роли и отвечает 302 на неё. Браузер идёт в S3 напрямую; S3 проверяет подпись и срок и выполняет запрос с правами роли `timecapsule-dev-app-role` (`GetObject` на `uploads/*`), здесь работают права роли.

**Какие настройки бакета и свойства подписанного URL не дают постороннему открыть вложение по прямому адресу объекта?** В бакете включён Block Public Access и отключены ACL, политика бакета разрешает доступ только через `Deny` по HTTPS, поэтому публичного доступа к объекту нет: запрос без подписи получает `403`. У подписанного URL подпись привязана к пути, методу и сроку (5 минут): подмена ключа даёт `SignatureDoesNotMatch`, просроченная ссылка даёт `Request has expired`. Имена файлов случайные (32 hex-символа), угадать их нельзя.

**Почему приложение отдаёт файлы через подписанный URL, а не открывает бакет для чтения всем?** Публичный бакет отдавал бы файлы любому, кто знает или перебрал имя, и право просмотра капсулы (только владельцу и только после открытия) невозможно было бы проверять: S3 не знает пользователей приложения. Подписанный URL сохраняет проверку прав в приложении, живёт 5 минут и передаёт трафик в обход сервера, поэтому файлы остаются закрытыми, а нагрузки на PHP нет.

**Как изменится схема, если вложения должны пережить отказ всего региона eu-central-1?** Нужна репликация бакета в другой регион (Cross-Region Replication): версионирование в исходном бакете уже включено, во втором создаётся бакет с версионированием, настраивается правило репликации и IAM-роль для него. Чтобы приложение работало при отказе региона, потребуется и второй экземпляр приложения и база в другом регионе с переключением DNS. Одной репликации достаточно только для сохранности данных, но не для доступности сервиса.

<!-- END -->
