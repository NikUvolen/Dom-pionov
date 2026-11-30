# Независимое review первой интеграции

Reviewer: /root/review, read-only, относительно eaa5914 и новых файлов. Вердикт: к окончательной приёмке не готово. Ниже findings; состояние исправлений требует повторной проверки.

## Critical
1. Stale ORM identity map под FOR UPDATE для Material и Order: конкурентная перепродажа материалов / оживление terminal заказа. Исполнитель исправляет lock ordering + populate_existing, regression race tests.
2. Частичные товарные возвраты округлялись независимо от распределённой скидки: возможен возврат больше нетто-цены и отрицательная выручка. Общий allocation и cumulative refund.
3. Concurrent POST forecast check-then-insert может задвоить ёмкость: сериализация по variety + pg race.

## Important
4. Цена может измениться между принятым quote и create: обязательный проверяемый quote fingerprint/token, 409 при изменении.
5. Repeat READY теряет template_id: сохранить либо перевести повтор в CUSTOM.
6. Frontend не refresh access cookie: single-flight refresh, retry с сохранением key.
7. Cron maintenance вызывал только recovery, а expiry только disabled beat: вызвать обе задачи.
8. Loyalty считал полностью возвращённые/неоплаченные COMPLETED: исключить.
9. Report period фильтровался в Python после чтения всех строк, materials N+1; нет single-export gate. SQL predicates/aggregates, limits, advisory lock.
10. received shadowing путал рубли платежей с метрами материала; exports нужен context label, typed dates.
11. Seller new-order/shortage notifications отсутствуют без привязки покупателя.
12. 3D async generation/unmount leaks: token и гарантированный dispose.
13. Каталог суммирует стадии, кнопка всегда BUD: availability_by_stage и выбор.
14. Missing dashboard/recommendation routes, approve SeasonPlan.
15. Auth лимиты IP+phone неатомарны и обходятся сменой номера; нужен отдельный IP/phone guard, recovery channel.
16. Router содержит transactions/business: вынести в services.
17. Media config MEDIA_ROOT против PRIVATE_MEDIA_DIR — исправлено orchestrator, volume/backup проверить.

## Полнота
Шестишаговый quiz/alternatives/conversion; готовые букеты/editing; seller CRUD/moderation; recovery; shortage workflow; полный Telegram; обязательные report filters/metrics; 3D packaging/ribbon/instancing ещё требовали завершения. Список исполнителей в *-report.md не означает готовность.

## Hallmark
recapture: существующая админка снята без входа. Нужны реальные orders/report/forms/constructor desktop/mobile. Главная читается и сохраняет цветочную идентичность, оснований для редизайна нет.
