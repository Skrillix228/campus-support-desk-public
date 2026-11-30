!macro customWelcomePage
  !define MUI_WELCOMEPAGE_TITLE "$(UniDeskWelcomeTitle)"
  !define MUI_WELCOMEPAGE_TEXT "$(UniDeskWelcomeBody)"
  !insertmacro MUI_PAGE_WELCOME
!macroend

LangString UniDeskWelcomeTitle 1049 "Вас приветствует мастер установки UniDesk"
LangString UniDeskWelcomeBody 1049 "Приложение для обращения в университетскую поддержку.$\r$\n$\r$\nНажмите «Далее», чтобы продолжить установку, или «Отмена», чтобы выйти."
