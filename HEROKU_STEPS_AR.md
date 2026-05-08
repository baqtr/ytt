# خطوات التشغيل من Heroku Dashboard

1. افتح Heroku Dashboard.
2. ادخل التطبيق: afdaa.
3. افتح Resources.
4. اجعل worker = 1 فقط.
5. لا تشغل web إذا لم تحتاجه.
6. افتح More > View logs.
7. انتظر ظهور `accepted`.

إذا ظهر `crashed` أو `status 137`:

- اجعل worker = 0 مؤقتًا.
- افتح Settings > Config Vars.
- اجعل:

```text
XMR_THREADS = 1
RESOURCE_PERCENT = 25
RANDOMX_MODE = light
```

- ثم شغّل worker = 1 مرة أخرى.
