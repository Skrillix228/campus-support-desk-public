# Campus Support Desk (UniDesk)

UniDesk — настольное приложение для университетской службы поддержки. Студент создаёт обращения и ведёт переписку, администратор отвечает и меняет статус.

## Архитектура и роли

React и TypeScript отвечают за интерфейс, Vite собирает его, Electron запускает окно Windows. FastAPI проверяет права, SQLAlchemy работает с SQLite, Alembic управляет схемой. PyInstaller упаковывает backend, Electron Builder и NSIS собирают установщик. В режиме разработки тот же FastAPI запускается через Docker Compose.

| Роль | Возможности |
|---|---|
| Student | Регистрация, создание обращения, просмотр и фильтрация своих обращений, чтение и отправка сообщений. |
| Admin | Общий список и статистика по статусам, просмотр переписки, ответы и изменение статуса. Учётная запись создаётся локальной CLI. |

FastAPI проверяет владельца обращения и роль для административных действий. Регистрация назначает роль Student. Пароли хешируются Argon2id, случайные bearer-токены действуют 12 часов и хранятся в SQLite как SHA-256-хеши. Токен интерфейса находится в памяти окна. Выход отзывает сессию. API проверяет заголовок `Host` на всех маршрутах.

## Установка на Windows

1. Откройте [GitHub Release v0.1.3](https://github.com/Skrillix228/campus-support-desk-public/releases/tag/v0.1.3) или [скачайте установщик Windows x64](https://github.com/Skrillix228/campus-support-desk-public/releases/download/v0.1.3/UniDesk-Setup-0.1.3-x64.exe).
2. При необходимости проверьте файл командой `Get-FileHash .\UniDesk-Setup-0.1.3-x64.exe -Algorithm SHA256` и сравните результат с SHA-256 в описании релиза.
3. Запустите файл, выберите каталог установки и откройте **UniDesk** через ярлык. Сборка рассчитана на Windows x64. Для обычного запуска Python, Node.js, Docker и Vite не требуются.

Если NSIS сообщает об ошибке целостности, сравните размер файла и SHA-256 с описанием релиза. При расхождении скачайте EXE заново из **Assets**. При совпадении сохраните точный текст ошибки и сведения о версии Windows.

Electron автоматически запускает встроенный FastAPI, ждёт миграций и проверки готовности. Backend слушает случайный порт на `127.0.0.1` и раздаёт готовый React. Запросы из окна получают одноразовый ключ запуска через Electron. При выходе приложение закрывает служебный канал и ожидает завершения backend.

Пользовательская база хранится в `%APPDATA%\UniDesk\data\support_tickets.db`. При обновлении схемы рядом сохраняется снимок для исходной ревизии. Журнал последнего запуска находится в `%APPDATA%\UniDesk\logs\backend.log`. База Docker отдельна от установленного приложения. Обычное удаление настроено на сохранение AppData. Проверка удаления в чистой Windows ещё предстоит.

UniDesk работает локально и не синхронизирует данные между компьютерами. При первом запуске на другом компьютере создаётся отдельная SQLite. При первом запуске установленной версии без администратора UniDesk создаёт локальный аккаунт `admin` и один раз показывает его случайный пароль в окне запуска. Сохраните пароль. Для базы с существующим администратором пароль не меняется. Если имя `admin` занято студентом, новый администратор получает имя с уникальным суффиксом. В Docker администратор по-прежнему создаётся через CLI.

Чтобы создать администратора в установленной базе, запустите приложение один раз, закройте его и выполните в обычном PowerShell. Замените путь установки и адрес на свои значения:

```powershell
$InstallDir = "$env:LOCALAPPDATA\Programs\UniDesk"
& "$InstallDir\resources\backend\unidesk-backend.exe" --data-dir "$env:APPDATA\UniDesk\data" create-admin --username support-admin --email admin@example.com
```

Установщик не подписан. Windows может показать предупреждение SmartScreen. Встроенный API предназначен для окна Electron. Для Swagger и Docker-разработки используйте команды ниже. Обновление, повторную установку и удаление проверяйте по [инструкции для изолированной Windows](evidence/stage-7-windows/03-clean-windows-checklist.md).

## Требования разработки

Windows x64, PowerShell, Python 3.12.10 через `py -3.12`, Node.js 22 и npm. Docker Engine и плагин Compose требуются для контейнерного режима.

Получение исходников:

```powershell
git clone https://github.com/Skrillix228/campus-support-desk-public.git
Set-Location campus-support-desk-public
```

Все команды ниже выполняются из корня репозитория. Порты по умолчанию — 8000 для API и 5173 для Vite. Для изменения портов скопируйте `.env.example` в `.env` и задайте целые значения без кавычек.

## Backend в Docker

```powershell
docker compose up --build --wait
Invoke-RestMethod http://127.0.0.1:8000/health
```

Ожидаемый ответ — `{"status":"ok"}`. Выключение контейнера — `docker compose down`.

Compose применяет миграции перед запуском Uvicorn. Файл `/data/support_tickets.db` хранится в именованном томе `sqlite_data`. Обычный `docker compose down` сохраняет том. В работающем контейнере миграции можно применить вручную:

```powershell
docker compose exec api python -m alembic upgrade head
docker compose exec api python -m alembic current
```

## Нативный backend и тесты

```powershell
py -3.12 --version
py -3.12 -m venv backend/.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
& .\backend\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
Push-Location backend
& .\.venv\Scripts\python.exe -m pytest
Pop-Location
.\scripts\dev.ps1 backend
```

Запустите один вариант backend на выбранном порту. Нативный режим и Compose используют один FastAPI-модуль.

Нативная база по умолчанию находится в `data/support_tickets.db` в корне репозитория. Для другого расположения задайте абсолютный путь в PowerShell перед миграцией и запуском backend, например `$env:UNIDESK_DB_PATH = 'C:/UniDesk/data/support_tickets.db'`. Нативная база и том Docker хранят данные независимо. Тесты создают отдельную временную SQLite и применяют к ней миграцию Alembic.

## Аутентификация backend

Регистрация принимает JSON с `username`, `email` и `password`. Логин содержит от 3 до 64 латинских букв, цифр и символов `_`, `.`, `-` и начинается с буквы или цифры. Пароль содержит от 12 до 128 символов, включая прописную и строчную буквы и цифру. Роль нового пользователя — `student`.

| Метод и маршрут | Назначение |
|---|---|
| `POST /api/auth/register` | Создать учётную запись студента |
| `POST /api/auth/login` | Получить bearer-токен по JSON с `username` и `password` |
| `GET /api/auth/me` | Получить профиль текущего пользователя |
| `POST /api/auth/logout` | Отозвать текущий токен |
| `GET /api/admin/ping` | Проверить доступ администратора |

Для защищённых запросов передайте `Authorization: Bearer <access_token>`. Токен действует 12 часов. В SQLite хранится его SHA-256 хеш. Схемы запросов и ответов доступны в локальном Swagger UI на `http://127.0.0.1:8000/docs`.

### Создание администратора

После применения миграций выполните одну из команд в зависимости от того, какую базу использует backend. Укажите свои логин и email. CLI запросит пароль и подтверждение интерактивно, без отображения ввода.

Нативно из корня проекта:

```powershell
Push-Location backend
try {
    & .\.venv\Scripts\python.exe -m app.create_admin --username support-admin --email admin@example.com
} finally {
    Pop-Location
}
```

В работающем контейнере:

```powershell
docker compose exec api python -m app.create_admin --username support-admin --email admin@example.com
```

## React и Electron

В новом окне PowerShell из корня проекта выполните:

```powershell
Push-Location apps/desktop
npm.cmd ci
Pop-Location
.\scripts\dev.ps1 frontend
```

Откройте `http://127.0.0.1:5173/` или запустите настольное окно в третьем терминале:

```powershell
.\scripts\dev.ps1 desktop
```

Dev-оболочка Electron подключается к уже запущенному Vite. Vite проксирует `/health` и `/api` в FastAPI. Если backend запустился позже интерфейса, перезагрузите окно для повторной проверки.

## Проверка фронтенда и сборка

```powershell
Push-Location apps/desktop
npm.cmd run typecheck
npm.cmd run build
Pop-Location
```

Vite пишет интерфейс в `apps/desktop/dist`, TypeScript пишет Electron main в `apps/desktop/dist-electron`.

## Локальная сборка Windows Installer

Из корня репозитория на Windows x64:

```powershell
.\scripts\build-windows.ps1
```

Скрипт устанавливает зависимости сборки и собирает PyInstaller `onedir`, Vite, Electron и NSIS. Установщик появляется в `apps/desktop/release/UniDesk-Setup-0.1.3-x64.exe`. Первой сборке нужен интернет для пакетов и инструментов сборки. При уже установленных npm-зависимостях доступен параметр `-UseInstalledDependencies`.

Для проверки отдельной базы можно задать абсолютный `UNIDESK_PROFILE_DIR` перед запуском установленного `UniDesk.exe`. Приложение поместит SQLite и журнал в указанный профиль.

Workflow `Windows installer` запускает тесты и сборку на Windows по ручному запуску или тегу `v*`. Результат доступен в GitHub Actions как артефакт `unidesk-windows-x64`.

## Материалы для сдачи

- [Редактируемый итоговый отчёт, DOCX](reports/UniDesk-Final-Report.docx) и [готовый итоговый отчёт для просмотра, PDF](reports/UniDesk-Final-Report.pdf).
- [Приложение со скриншотами, PDF](reports/UniDesk-Evidence-Appendix.pdf) и [презентация, PPTX](reports/UniDesk-Defense.pptx).
- [Проверки оформления и сборки 0.1.1](evidence/installer-0.1.1/README.md).
- [Статус и результаты этапов](PROJECT_STATUS.md).
- [Скриншоты установленного UniDesk и терминала](evidence/final-report), [проверки безопасности](evidence/stage-5-security-tests), [ручная приёмка frontend](evidence/stage-6-frontend/01-frontend-acceptance.md).
- [Проверка Windows-упаковки](evidence/stage-7-windows/01-packaging-verification.md) и [инструкция приёмки на чистой Windows](evidence/stage-7-windows/03-clean-windows-checklist.md).
