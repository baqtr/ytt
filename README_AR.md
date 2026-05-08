# Heroku XMR Miner - نسخة آمنة 25%

هذه النسخة مصممة لتقليل مشكلة Heroku `Process exited with status 137` عبر:

- إجبار `XMR_THREADS=1` في الوضع الآمن.
- تشغيل `RANDOMX_MODE=light` لتقليل استهلاك الذاكرة.
- تحديد `RESOURCE_PERCENT=25`.
- تشغيل Duty Cycle لتقليل الاستهلاك المتوسط.
- تجاهل إعدادات Heroku القديمة غير الآمنة إذا كان `config.env` يحتوي قيمًا آمنة.

## أين أضع عنوان المحفظة؟

ضع عنوان XMR في ملف:

```bash
config.env
```

غيّر السطر:

```bash
XMR_WALLET="PUT_YOUR_XMR_RECEIVE_ADDRESS_HERE"
```

إلى:

```bash
XMR_WALLET="عنوان_XMR_الخاص_بك"
```

ضع فقط عنوان Receive، ولا تضع كلمات الاسترداد.

## تشغيل Heroku من الموقع

1. ارفع الملفات إلى GitHub أو Heroku حسب طريقتك.
2. تأكد أن `Procfile` موجود.
3. من Heroku > Resources شغّل فقط:

```text
worker = 1
```

ولا تشغل أكثر من Worker.

## إذا عندك Config Vars قديمة

ادخل إلى Heroku > Settings > Config Vars واحذف أو عدّل أي قيمة قديمة مثل:

```text
XMR_THREADS = 8
```

اجعلها:

```text
XMR_THREADS = 1
RESOURCE_PERCENT = 25
RANDOMX_MODE = light
```

لكن هذه النسخة تفضّل `config.env` لتجنب القيم القديمة.

## علامة النجاح

في Logs إذا رأيت:

```text
accepted
```

فالتعدين يعمل.

## إذا ظهر status 137 مرة أخرى

هذا يعني أن Heroku قتل العملية بسبب الموارد أو سياسة المنصة. تأكد من:

- worker = 1 فقط.
- XMR_THREADS = 1.
- RANDOMX_MODE = light.
- لا توجد عمليات Worker كثيرة.

هذه النسخة لا تضمن الربح؛ هي فقط تقلل الاستهلاك لتجنب القتل.
