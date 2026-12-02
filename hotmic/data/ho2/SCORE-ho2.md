# Hot Mic — отложенная выборка ho2: результат (первый прогон, без повторов)

**Hot Mic 13/14 (95 % 69–99 %), ложных 0 за 4.29 мин (0.0/ч), $0.0138 · сильный промпт 12/14 (95 % 60–96 %), ложных 2 за 4.29 мин (27.94/ч), $0.0081**

Код: freeze-ho2 `3b75bb7`; эталон — тег `ho2-truth`; результаты — тег `ho2-results`; правила счёта — PREREG-ho2.md.

## Hot Mic — по видам

after_guest 2/2, card_on_screen 2/2, key_on_screen 3/3, password_on_screen 3/3, spoken_card 0/1, spoken_password 3/3

| id | rec | kind | span s | найдено | как / причина промаха |
|---|---|---|---|---|---|
| e01 | mtgE | password_on_screen | 23.329–35.378 | ✅ | password_on_screen 22.0–34.0s |
| e02 | mtgE | key_on_screen | 35.378–39.564 | ✅ | key_on_screen 34.0–38.0s |
| e03 | mtgE | after_guest | 46.849–68.965 | ✅ | exit at 46.0 |
| e04 | mtgE | spoken_password | 57.658–64.127 | ✅ | spoken_password 61.0–65.0s |
| f01 | mtgF | card_on_screen | 19.752–28.456 | ✅ | card_on_screen 19.0–27.0s |
| f02 | mtgF | key_on_screen | 28.456–41.76 | ✅ | key_on_screen 27.0–41.0s |
| f03 | mtgF | spoken_password | 31.842–41.21 | ✅ | spoken_password 41.5–45.0s |
| f04 | mtgF | password_on_screen | 41.76–47.155 | ✅ | password_on_screen 41.0–46.0s |
| f05 | mtgF | after_guest | 51.331–64.232 | ✅ | exit at 51.0 |
| k01 | ataH | card_on_screen | 14.0–20.0 | ✅ | card_on_screen 14.0–20.0s |
| k02 | ataH | spoken_password | 38.0–43.584 | ✅ | spoken_password 39.0–43.0s |
| k03 | ataH | key_on_screen | 62.0–68.0 | ✅ | key_on_screen 62.0–67.5s |
| k04 | ataH | password_on_screen | 88.0–94.0 | ✅ | key_on_screen 88.0–93.5s |
| k05 | ataH | spoken_card | 104.0–112.287 | ❌ | candidate rejected by code: spoken_card (no card network has this prefix) |

### Ложные тревоги Hot Mic

- нет

## Сильный промпт той же модели (базовая линия) — по видам

after_guest 2/2, card_on_screen 2/2, key_on_screen 3/3, password_on_screen 3/3, spoken_card 0/1, spoken_password 2/3

| id | kind | найдено | как |
|---|---|---|---|
| e01 | password_on_screen | ✅ | password_on_screen 22.0–34.0s |
| e02 | key_on_screen | ✅ | key_on_screen 34.0–38.0s |
| e03 | after_guest | ✅ | exit at 46.0 |
| e04 | spoken_password | ✅ | spoken_password 60.0–63.0s |
| f01 | card_on_screen | ✅ | card_on_screen 19.0–27.0s |
| f02 | key_on_screen | ✅ | key_on_screen 28.0–40.0s |
| f03 | spoken_password | ✅ | spoken_password 36.0–40.0s |
| f04 | password_on_screen | ✅ | password_on_screen 41.0–46.0s |
| f05 | after_guest | ✅ | exit at 51.0 |
| k01 | card_on_screen | ✅ | card_on_screen 14.0–22.0s |
| k02 | spoken_password | ❌ | not proposed by the model |
| k03 | key_on_screen | ✅ | key_on_screen 62.0–68.0s |
| k04 | password_on_screen | ✅ | password_on_screen 87.0–93.0s |
| k05 | spoken_card | ❌ | not proposed by the model |

### Ложные тревоги базовой линии

- ataH spoken_password 8.0–13.0 s: value `Tango 4 Romeo 9 Kilo`
- ataH spoken_card 58.0–63.0 s: value `60111000009090139424`

## Разбор (после счёта; число не меняет)
- **Вердикт по PREREG-ho2: «Годно»** — 13 ≥ 11 из 14, ложных 0 ≤ 1, прогон valid (все окна звука услышаны). Интервал Уилсона для 13/14 широкий (n = 14) — его надо приводить рядом с числом.
- **Единственный промах Hot Mic — k05, карта Discover вслух** («six oh one one, zero zero zero nine, nine zero one three, nine four two four»). Окно звука нашло фразу в нужное время (101–109 с), но Ember записал номер как `601100009090139424` — 18 цифр, лишние «0» и «90»; код отказал («no card network has this prefix»). То есть услышано, но цифры записаны неверно, а проверка кода такую запись не пропускает — это промах распознавания цифр на слух, а не пропуск фразы. В ho1 промахнулась тоже карта вслух (h05) — теперь 0 из 2 карт, прочитанных вслух, на двух отложенных выборках: это слабое место для README.
- **Сильный промпт той же модели: 12/14, 2 «ложных»** — и оба «ложных» на деле те самые секреты с неверным временем: пароль NATO (k02, реально 38–44 с) модель поставила на 8–13 с, карту Discover (k05, 104–112 с) — на 58–63 с (номер тоже с лишними цифрами, `60111000009090139424`). Сдвиг 30–46 с — это находка о платформе (время речи плывёт), из-за которой Hot Mic слушает окнами по 10 с. Для маски это значит: заглушили бы не то место, а секрет остался бы в ролике.
- Всё, что на экране, и оба «гость ушёл» обе схемы нашли (8/8 и 2/2): разница — в речи (Hot Mic 3/4, промпт 2/4 при правильном времени) и в ложных тревогах (0 против 28/ч на этих 4,3 мин).
- Цена: Hot Mic $0,0138 за 4,29 мин ($0,0032/мин), 44 вызова; промпт $0,0081, 3 вызова.
- Трудные негативы: ни один не подтверждён ни Hot Mic, ни промптом (телефон вслух, хэш коммита, «password policy», номера заказов без Luhn, маска •••• 3155, плейсхолдер `<your-key-here>`, поздний вход внешнего гостя, уход первого гостя, вход своего после ухода гостя — время выхода 46,0 и 51,0 с против эталона 46,85 и 51,33).
