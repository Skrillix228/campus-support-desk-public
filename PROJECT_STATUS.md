# Campus Support Desk (UniDesk) — статус проекта

| Этап | Статус | Коммит |
|---|---|---|
| 1. Основа проекта | Завершён | `8b164b4` — `chore: initialize project foundation` |
| 2. SQLite и миграции | Завершён | `fd266d9` — `feat: add database models and migrations` |
| 3. Аутентификация и роли | Завершён | `4033783` — `feat: add authentication and role-based access` |
| 4. API обращений | Завершён | `7ee5559` — `feat: add secure ticket management API` |
| 5. Проверка и исправление безопасности | Завершён | `f72921d` — `security: validate local host headers` |
| 6. Frontend | Завершён | `feat: complete frontend application` |
| 7. Windows-упаковка | Собрана и проверена локально | `v0.1.0` |
| 8. Материалы к сдаче и оформление | Подготовлены PDF, приложение с доказательствами и фирменный установщик | `v0.1.1` |

## Архитектура

Electron (React, TypeScript, Vite) запускает FastAPI sidecar из пакета PyInstaller и открывает интерфейс после миграций и проверки готовности. SQLAlchemy и Alembic работают с SQLite в `%APPDATA%\UniDesk\data`. Для разработки используются FastAPI в Docker Compose и отдельный Vite. Установщик Windows собирается через Electron Builder и NSIS.

Студент управляет своими обращениями и перепиской. Администратор видит общий список и статистику, отвечает и меняет статусы. FastAPI проверяет роль и владельца на сервере. Argon2id защищает хеши паролей, bearer-сессии действуют 12 часов и отзываются при выходе. Заголовок `Host` проверяется на всём API.

## Итог этапа 5

- **pytest:** 38 тестов прошли, одно предупреждение Starlette TestClient об устаревшем API AnyIO.
- **HTTP smoke:** 10 из 10 проверок прошли. BOLA — `404`, BFLA — `403`, статус остался `open`, запрос без токена — `401`. [HTTP-отчёт](evidence/stage-5-security-tests/04-http-security-results.md)
- **Host:** `localhost:8000` и `127.0.0.1:8000` вернули `200` на `/health`. Все операции API отклоняют постороннее имя с `400`. DNS rebinding в браузере не запускался. [Отчёт об исправлении](evidence/stage-5-security-tests/05-vulnerability-remediation.md)
- **Docker и Alembic:** контейнер `healthy`, ревизия `0002 (head)`, расхождений со схемой нет.

## Итог этапа 6

- Вход, регистрация студента, получение профиля, ошибки API и выход с подтверждением. Bearer-токен хранится в памяти окна.
- Student видит свои обращения, ищет и фильтрует список, создаёт обращение, читает детали и переписку, отправляет сообщения.
- Admin видит все обращения, счётчики по четырём статусам, переписку и форму ответа. Смена статуса требует подтверждения.
- Детали обращения возвращают историю сообщений через существующий `GET /api/tickets/{ticket_id}` после серверной проверки доступа. Миграции и настройки Electron сохранены.

### Изменённые файлы

- `apps/desktop/src/App.tsx`, `Auth.tsx`, `Dashboard.tsx`, `api.ts`, `styles/base.css`.
- `backend/app/tickets/routes.py`, `backend/app/tickets/schemas.py`, `backend/tests/test_tickets.py`.
- `backend/app/create_admin.py`, `backend/app/auth/schemas.py`, `backend/tests/test_create_admin.py` — диагностика интерактивного создания администратора и тесты.
- `evidence/stage-6-frontend/01-frontend-acceptance.md` — отчёт о ручной приёмке и финальных проверках.
- `PROJECT_STATUS.md`.

### Проверки

- `npm.cmd run build`: Vite production build, проверка TypeScript и компиляция Electron прошли. В `package.json` нет команд frontend lint или unit tests.
- Backend pytest: 50 тестов прошли, одно прежнее предупреждение Starlette TestClient. Docker `healthy`, `GET /health` вернул HTTP 200, Alembic на `0002 (head)`. `alembic check` не обнаружил расхождений со схемой.
- Реальное окно Electron с Vite-прокси, FastAPI и отдельной файловой SQLite: регистрация, неверный и верный вход, создание заявки, чтение истории после повторного открытия, ответ администратора, смена статуса и обновление счётчиков, просмотр ответа студентом и выход. При ширине 390 px горизонтальная прокрутка не появилась.
- Пользователь вручную подтвердил в видимом Electron регистрацию и вход студента, создание обращения с сообщением, просмотр и ответ администратора, переход в `In progress` и отображение ответа и статуса после повторного входа студента. [Отчёт о приёмке](evidence/stage-6-frontend/01-frontend-acceptance.md)

### Запуск в PowerShell

Из корня репозитория, при установленных зависимостях:

```powershell
docker compose up --build --wait
# В отдельных терминалах:
.\scripts\dev.ps1 frontend
.\scripts\dev.ps1 desktop
```

Для ручной проверки роли Admin создайте учётную запись в той же базе командой из [README](README.md).

## Итог этапа 7

- PyInstaller включает FastAPI, Alembic и зависимости. Electron запускает sidecar на динамическом loopback-порту, ждёт готовности, открывает готовый React и закрывает sidecar при выходе.
- SQLite в `%APPDATA%\UniDesk\data`. Миграция `0001 → 0002` и резервный снимок проверены на отдельном профиле.
- Установщик Windows NSIS x64 — `apps/desktop/release/UniDesk-Setup-0.1.0-x64.exe`. Автоматизированный сценарий в установленном Electron подтвердил регистрацию, создание обращения, отправку сообщения и сохранность после перезапуска.
- 50 backend-тестов прошли. Пройдены проверка TypeScript, production build Vite, компиляция Electron, PyInstaller, NSIS и отдельная проверка Docker dev. [Отчёт и снимок](evidence/stage-7-windows/01-packaging-verification.md)

## До финальной сдачи

В доступном VirtualBox зарегистрированы Linux-гости. Windows Sandbox не обнаружен, доступность его компонента не удалось проверить без повышения прав Windows. Повторную установку, обновление установщиком и удаление не запускали на основной системе. [Пошаговая проверка в чистой Windows](evidence/stage-7-windows/03-clean-windows-checklist.md)

## Релиз 0.1.1

- Добавлены фирменный значок Windows, русское приветствие NSIS и окно ожидания FastAPI. Версия desktop и установщика — 0.1.1. Версия API в OpenAPI осталась 0.1.0, контракт не менялся.
- Локально пройдены 50 backend-тестов с одним предупреждением Starlette, TypeScript, Vite production, компиляция Electron, PyInstaller и NSIS. Приветствие NSIS проверено в реальном окне. В отдельном профиле `win-unpacked` проверены регистрация, вход, создание обращения и его сохранение после полного перезапуска. [Отчёт о проверках](evidence/installer-0.1.1/README.md)
- Полный проход установки 0.1.1, проверка ярлыков и деинсталлятора, обновление, удаление и проверка на другом физическом компьютере остаются открытыми. Установщик не подписан.
- [Итоговый PDF](reports/UniDesk-Final-Report.pdf), [приложение со снимками](reports/UniDesk-Evidence-Appendix.pdf) и [презентация](reports/UniDesk-Defense.pptx). Установщик доступен отдельно в [релизе v0.1.1](https://github.com/Skrillix228/campus-support-desk-public/releases/tag/v0.1.1).

В публичной копии на трёх снимках этапа 5 закрыты локальные пути и персонализированные приглашения терминала. PDF-приложение использует эти версии снимков. Исторические подтверждения для 0.1.0 сохранены.
