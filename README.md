# PitchLab

**Українською.** PitchLab – офлайн-тренажер українською мовою з комунікації у сфері кібербезпеки: як пояснити ризик, представити дослідження й захистити інноваційне рішення. П’ять модулів: матеріал, приклад, практичні завдання, тест і тренажер діалогу з самооцінкою. Відповіді зберігаються лише на пристрої користувача; є режими «Мій пристрій» і «Спільний комп’ютер», портфоліо у TXT і резервна копія JSON.

**English.** PitchLab is an offline Ukrainian-language trainer for communication in cybersecurity: explaining risk, presenting research and defending an innovative solution. Five modules with reading, worked example, practice tasks, quiz and a dialogue trainer with self-assessment. Answers stay on the user’s device.

- Онлайн / Online: https://olenachepurna.github.io/pitchlab/
- Автор / Author: Olena Chepurna, ORCID [0000-0002-1432-0799](https://orcid.org/0000-0002-1432-0799)

## Версії / Builds

| Платформа | Як запустити |
|---|---|
| Веб | відкрити `web/index.html` у сучасному браузері або за посиланням вище |
| Windows 10/11 | `PitchLab.exe` (див. Releases); відкриває курс в окремому профілі Microsoft Edge або Google Chrome |
| Android 8+ | APK (див. Releases, коли буде зібрано) |

## Збирання / Building

- Windows (Go 1.22+): `bash build.sh windows`
- Android (Android SDK 35, build-tools 35.0.0, JDK, власний ключ підпису): `bash build.sh android`

## Тести / Tests

- Модульні: `node tests/test.cjs`
- Браузерні (Python 3, Playwright, Google Chrome): сценарії в `tests/`; результати кожного кандидата – у `tests/rc12` … `tests/rc15`.
- Докладно: [TESTING.md](TESTING.md). Історія змін: [CHANGELOG.md](CHANGELOG.md). Історія розробки: [docs/development-history.md](docs/development-history.md).

## Ліцензії / Licences

- Код: MIT, див. [LICENSE](LICENSE).
- Навчальні матеріали: CC BY 4.0, див. [LICENSE-CONTENT.md](LICENSE-CONTENT.md).

## Як цитувати / How to cite

Див. [CITATION.cff](CITATION.cff).

## Політика підпису коду / Code signing policy

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Статус / Status: заявка готується; Windows-версія 1.0.0 поки без підпису, контрольна сума SHA-256 – у релізі. / Application in preparation; the 1.0.0 Windows build is unsigned, its SHA-256 checksum is in the release.
- Підписуються лише EXE-файли, зібрані з цього репозиторію робочим процесом [build.yml](.github/workflows/build.yml); кожен підпис схвалюється вручну. / Only executables built from this repository by [build.yml](.github/workflows/build.yml) are signed; every signing request is approved manually.
- Ролі / Team roles: committers, reviewers and approvers – [Olena Chepurna](https://github.com/OlenaChepurna).
- Повний текст і політика конфіденційності / Full policy and privacy policy: <https://olenachepurna.github.io/code-signing/>

## Конфіденційність / Privacy

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. PitchLab не передає даних в інтернет; відповіді зберігаються лише на пристрої користувача.
