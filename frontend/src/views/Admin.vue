<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { request } from "../api.mjs";
import { date, money } from "../format";
import BouquetComposition from "../owner/BouquetComposition.vue";
import DateInput from "../owner/DateInput.vue";
import OwnerIcon from "../owner/OwnerIcon.vue";
import PhotoUpload from "../owner/PhotoUpload.vue";
import RevenueChart from "../owner/RevenueChart.vue";
import "../owner/owner.css";

type Row = Record<string, any>;
const route = useRoute();
const nav = [
  ["dashboard", "Главная"],
  ["orders", "Заказы"],
  ["garden", "Мой сад"],
  ["assortment", "Ассортимент"],
  ["customers", "Клиенты"],
  ["reports", "Отчёты"],
];
const section = computed(() =>
  nav.some((n) => n[0] === route.params.section)
    ? String(route.params.section)
    : "dashboard",
);
const title = computed(
  () => nav.find((n) => n[0] === section.value)?.[1] || "Главная",
);
const tabs: Record<string, string[]> = {
  garden: ["Карта сада", "Остатки", "Журнал срезки"],
  orders: ["Активные", "Предзаказы", "Выполненные", "Отменённые", "Все"],
  assortment: ["Сорта и цены", "Готовые букеты", "Материалы", "Движение", "Нормы"],
  customers: ["Список клиентов", "Скидки"],
  reports: ["План на сезон", "План-факт", "Аналитический отчёт"],
};
const sub = ref(0),
  state = ref<Row>({
    plots: [],
    bushes: [],
    varieties: [],
    batches: [],
    materials: [],
    movements: [],
    templates: [],
    customers: [],
    loyalty: [],
    purchases: [],
    preorder_checks: [],
  }),
  orders = ref<Row[]>([]),
  user = ref<Row | null>(null),
  loading = ref(true),
  busy = ref(false),
  error = ref(""),
  message = ref(""),
  selected = ref<Row | null>(null),
  modal = ref(""),
  form = reactive<Row>({}),
  harvest = reactive<Row>({ cut_date: today(), quantity: 1, stage: "BUD" }),
  position = ref({ x: 0.5, y: 0.5 }),
  mapZoom = ref(1),
  showHiddenMaterials = ref(false),
  reportView = ref("sales"),
  planHistory = ref<Row[]>([]);
const currentYear = new Date().getFullYear(),
  plan = ref<Row | null>(null),
  report = ref<Row | null>(null),
  period = reactive({ start_date: `${currentYear}-01-01`, end_date: today() }),
  planForm = reactive<Row>({
    year: currentYear,
    start_date: `${currentYear}-01-01`,
    end_date: `${currentYear}-12-31`,
    planned_revenue: 0,
  });
const mockParam = new URLSearchParams(location.search).get("mockup");
if (import.meta.env.DEV && mockParam === "0")
  sessionStorage.removeItem("mockup");
const isMock =
  import.meta.env.DEV &&
  (mockParam === "1" || sessionStorage.getItem("mockup") === "1");
if (isMock) sessionStorage.setItem("mockup", "1");
function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
const statuses: Record<string, string> = {
  CREATED: "Новый",
  CONFIRMED: "Подтверждён",
  ASSEMBLING: "Собирается",
  ASSEMBLED: "Готов к выдаче",
  DELIVERY_PENDING: "Ожидает выдачи",
  COMPLETED: "Выполнен",
  CANCELLED: "Отменён",
  BUD: "Бутон",
  OPEN: "Раскрытый",
  IN: "Поступление",
  OUT: "Расход",
  PICKUP: "Самовывоз",
  TAXI: "Такси",
  WEB: "Сайт",
  PHONE: "Телефон",
  MESSENGER: "Мессенджер",
  RIBBON: "Лента",
  PAPER: "Бумага",
  FILM: "Плёнка",
  OTHER: "Другое",
};
function label(v: any) {
  return statuses[String(v)] || String(v ?? "—");
}
function entity(key: string, id: any) {
  return state.value[key]?.find((r: Row) => r.id === Number(id));
}
function vname(id: any) {
  return entity("varieties", id)?.name || "—";
}
function pname(id: any) {
  const p = entity("plots", id);
  return p?.name || p?.code || "—";
}
function plotPolygon(value: any): number[][] {
  return Array.isArray(value)
    ? value.filter(
        (point: any) =>
          Array.isArray(point) &&
          point.length === 2 &&
          Number.isFinite(Number(point[0])) &&
          Number.isFinite(Number(point[1])),
      )
    : [];
}
function polygonArea(points: number[][]) {
  return (
    Math.abs(
      points.reduce((sum, point, index) => {
        const next = points[(index + 1) % points.length];
        return sum + point[0] * next[1] - next[0] * point[1];
      }, 0),
    ) / 2
  );
}
function pointInPlot(x: number, y: number, points: number[][]) {
  let inside = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const [xi, yi] = points[i];
    const [xj, yj] = points[j];
    if (
      (yi > y) !== (yj > y) &&
      x < ((xj - xi) * (y - yi)) / (yj - yi) + xi
    )
      inside = !inside;
  }
  return inside;
}
function plotAt(x: number, y: number) {
  return (
    state.value.plots
      .map((p: Row) => ({ plot: p, points: plotPolygon(p.points) }))
      .filter(
        (item: Row) =>
          item.points.length >= 3 && pointInPlot(x, y, item.points),
      )
      .sort(
        (a: Row, b: Row) => polygonArea(a.points) - polygonArea(b.points),
      )[0]?.plot || null
  );
}
function svgPoints(points: number[][]) {
  return points.map((point) => point.join(",")).join(" ");
}
const plotColors = [
  "#b23b5d",
  "#2f7d63",
  "#3c6ea5",
  "#b1762a",
  "#7a4f9e",
  "#2f8f90",
  "#a64b33",
  "#667a2b",
];
function plotColor(plot: Row) {
  return (
    plot?.color ||
    plotColors[(Number(plot?.id || 1) - 1) % plotColors.length] ||
    plotColors[0]
  );
}
function nextPlotColor() {
  const used = new Set(state.value.plots.map((p: Row) => plotColor(p)));
  return (
    plotColors.find((color) => !used.has(color)) ||
    plotColors[state.value.plots.length % plotColors.length]
  );
}
function plotBushCount(id: number) {
  return state.value.bushes.filter((b: Row) => b.plot_id === id).length;
}
function bushStatusCount(status: string) {
  return state.value.bushes.filter(
    (b: Row) => b.is_active && (b.cut_status || "NONE") === status,
  ).length;
}
async function deletePlot(plot: Row) {
  await action(`/admin/plots/${plot.id}`, {}, "DELETE");
}
function plotClick(event: MouseEvent) {
  const points = plotPolygon(form.points);
  if (points.length >= 200) return;
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  form.points = [
    ...points,
    [
      Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)),
      Math.max(0, Math.min(1, (event.clientY - box.top) / box.height)),
    ],
  ];
}
function undoPlotPoint() {
  form.points = plotPolygon(form.points).slice(0, -1);
}
function mname(id: any) {
  return entity("materials", id)?.name || "—";
}
function resetForm(values: Row = {}) {
  Object.keys(form).forEach((k) => delete form[k]);
  Object.assign(form, values);
}
function close() {
  error.value = "";
  modal.value = "";
  selected.value = null;
  resetForm();
}
function open(kind: string, row?: Row) {
  if (kind === "material" && row)
    row = {
      ...row,
      kind: label(row.kind),
      category: row.category || row.kind_code,
    };
  error.value = "";
  message.value = "";
  modal.value = kind;
  selected.value = row || null;
  resetForm(
    row
      ? JSON.parse(JSON.stringify(row))
      : (
          {
            variety: {
              name: "",
              color_group: "",
              unit_price: 0,
              description: "",
              priority: false,
              active: true,
            },
            material: {
              name: "",
              kind: "Лента",
              category: "RIBBON",
              per_bouquet: 1,
              color: "#f2cad7",
              unit: "шт.",
              unit_price: 0,
              stock: 0,
              min_stock: 0,
              active: true,
            },
            template: {
              name: "",
              description: "",
              published: false,
              flowers: [],
              materials: [],
            },
            loyalty: { min_orders: 1, discount_percent: 0 },
            plot: { name: "", points: [], color: nextPlotColor() },
            customer: { name: "", phone: "" },
            batch: { expires_on: null, priority: false },
            manual: {
              recipient_name: "",
              recipient_phone: "",
              desired_date: today(),
              fulfillment: "PICKUP",
              channel: "PHONE",
              is_preorder: false,
              flowers: [
                {
                  variety_id: state.value.varieties.find((v: Row) => v.active)
                    ?.id,
                  stage: "BUD",
                  quantity: 1,
                },
              ],
              materials: [],
            },
            writeoff: { write_off_date: today(), quantity: 1, reason: "" },
            movement: {
              material_id: state.value.materials[0]?.id,
              moved_on: today(),
              operation_kind: "IN",
              quantity: 1,
              comment: "",
            },
            plant: {
              plot_id: state.value.plots[0]?.id,
              variety_id: state.value.varieties[0]?.id,
              is_active: true,
              x_norm: position.value.x,
              y_norm: position.value.y,
            },
          } as Row
        )[kind] || {},
  );
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [me, s, o] = await Promise.all([
      request("/auth/me"),
      request("/admin/state"),
      request("/orders"),
    ]);
    if (me.role !== "SELLER")
      throw Error("Раздел доступен владельцу хозяйства");
    user.value = me;
    state.value = s;
    orders.value = o;
    await loadReports();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
let reportRequest = 0;
const readingPlan = ref(false);
async function loadReports() {
  const version = ++reportRequest;
  if (!["reports", "dashboard"].includes(section.value)) return;
  try {
    const year = section.value === "dashboard" ? currentYear : planForm.year;
    readingPlan.value = true;
    const res = await request("/admin/plan?year=" + year);
    if (version !== reportRequest) return;
    plan.value = res;
    Object.assign(planForm, plan.value);
    planRows.value = plan.value?.lines.map((l: Row) => ({ ...l })) || [];
    planHistory.value = await request("/admin/plan-history?year=" + year);
    if (version !== reportRequest) return;
    if (section.value === "reports") await preview();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    if (version === reportRequest) readingPlan.value = false;
  }
}
async function preview() {
  try {
    error.value = "";
    report.value = await request(
      "/admin/report?start_date=" +
        period.start_date +
        "&end_date=" +
        period.end_date,
    );
  } catch (e) {
    error.value = (e as Error).message;
  }
}
const pending = new Map<string, string>();
async function action(
  path: string,
  body: any,
  method = "POST",
  after?: () => void,
) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  message.value = "";
  const signature = method + path + JSON.stringify(body);
  const token = pending.get(signature) || crypto.randomUUID();
  pending.set(signature, token);
  try {
    await request(path, {
      method,
      headers: { "X-Operation": token },
      body: body instanceof FormData ? body : JSON.stringify(body),
    });
    pending.delete(signature);
    message.value = "Изменения сохранены";
    after?.();
    await load();
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
async function saveResource(resource: string, kind: string) {
  const body = { ...form };
  delete body.id;
  delete body.available;
  delete body.price;
  delete body.color_ref;
  delete body.sale_price;
  delete body.visualProfile;
  delete body.color;
  delete body.availability;
  delete body.paid_orders;
  if (kind === "material") {
    body.color = form.color;
    body.kind = label(form.kind);
    body.category = form.category || form.kind;
    if (selected.value) delete body.stock;
  }
  if (kind === "template") {
    body.flowers = (body.flowers || []).map((x: Row) => ({
      variety_id: Number(x.variety_id),
      stage: x.stage,
      quantity: Number(x.quantity),
    }));
    body.materials = (body.materials || []).map((x: Row) => ({
      material_id: Number(x.material_id),
      quantity: Number(x.quantity),
    }));
  }
  await action(
    `/admin/${resource}${selected.value ? "/" + selected.value.id : ""}`,
    body,
    selected.value ? "PATCH" : "POST",
    close,
  );
}
async function upload(file: File) {
  const data = new FormData();
  data.append("file", file);
  busy.value = true;
  error.value = "";
  try {
    const res = await request("/admin/photo", { method: "POST", body: data });
    form.photo_url = res.photo_url;
    message.value = "Фото загружено";
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
async function orderPhoto(file: File) {
  if (!selected.value) return;
  const data = new FormData();
  data.append("file", file);
  await action(`/admin/orders/${selected.value.id}/photo`, data, "POST", close);
}
async function patchOrder(patch: Row) {
  if (selected.value)
    await action(`/admin/orders/${selected.value.id}`, patch, "PATCH", close);
}
function selectedBush(row: Row) {
  selected.value = row;
  moving.value = false;
  message.value = "";
}
function mapClick(event: MouseEvent) {
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  position.value = {
    x: Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)),
    y: Math.max(0, Math.min(1, (event.clientY - box.top) / box.height)),
  };
  const plot = plotAt(position.value.x, position.value.y);
  if (moving.value && selected.value) {
    Object.assign(selected.value, {
      x_norm: position.value.x,
      y_norm: position.value.y,
      plot_id: plot?.id ?? selected.value.plot_id,
    });
    moving.value = false;
    message.value = "Выбрано новое место. Сохраните куст.";
  } else {
    selected.value = null;
    open("plant");
    if (plot) {
      form.plot_id = plot.id;
      message.value = `Участок: ${plot.name}`;
    }
  }
}
function startWriteOff(row: Row) {
  open("writeoff", row);
  form.write_off_date = today();
  form.quantity = 1;
  form.reason = "";
}
function startOpening(row: Row) {
  open("opening", row);
  form.quantity = 1;
}
async function saveCustomer() {
  const editing = selected.value;
  await action(
    editing ? `/admin/customers/${editing.id}/edit` : "/admin/customers/new",
    { name: form.name, phone: form.phone },
    editing ? "PATCH" : "POST",
    close,
  );
}
async function saveBush() {
  if (!selected.value) return;
  await action(
    `/admin/bushes/${selected.value.id}`,
    {
      x_norm: selected.value.x_norm,
      y_norm: selected.value.y_norm,
      planted_year: selected.value.planted_year || null,
      variety_id: Number(selected.value.variety_id),
      plot_id: Number(selected.value.plot_id),
      is_active: selected.value.is_active,
      cut_status: selected.value.cut_status || "NONE",
    },
    "PATCH",
    () => {
      selected.value = null;
    },
  );
}

async function saveManual() {
  await action(
    "/orders",
    {
      items: [
        {
          kind: form.template_id ? "READY" : "CUSTOM",
          source: "MANUAL",
          template_id: form.template_id || null,
          flowers: form.template_id ? [] : form.flowers,
          materials: form.template_id ? [] : form.materials,
        },
      ],
      fulfillment: form.fulfillment,
      desired_date: form.desired_date,
      recipient_name: form.recipient_name,
      recipient_phone: form.recipient_phone,
      comment: form.comment || "",
      channel: form.channel,
      is_preorder: form.is_preorder,
    },
    "POST",
    close,
  );
}
async function savePlan() {
  if (readingPlan.value || plan.value?.year !== planForm.year) return;
  await action(
    "/admin/plan",
    {
      year: Number(planForm.year),
      start_date: planForm.start_date,
      end_date: planForm.end_date,
      planned_revenue: planRows.value.length
        ? 0
        : Number(planForm.planned_revenue),
      lines: planRows.value.map((r) => ({
        variety_id: r.variety_id,
        quantity: r.quantity,
      })),
    },
    "PUT",
  );
}
const visibleOrders = computed(() =>
  orders.value.filter(
    (o) =>
      (!pickup.value || o.desired_date === pickup.value) &&
      (sub.value === 0
        ? !["COMPLETED", "CANCELLED"].includes(o.status) && !o.is_preorder
        : sub.value === 1
          ? o.is_preorder && !["COMPLETED", "CANCELLED"].includes(o.status)
          : sub.value === 2
            ? o.status === "COMPLETED"
            : sub.value === 3
              ? o.status === "CANCELLED"
              : true),
  ),
);
const upcoming = computed(() =>
  orders.value
    .filter((o) => !["COMPLETED", "CANCELLED"].includes(o.status))
    .sort((a, b) =>
      String(a.desired_date).localeCompare(String(b.desired_date)),
    )
    .slice(0, 5),
);
const stock = computed(() => {
  const map = new Map<string, Row>();
  for (const b of state.value.batches) {
    const k = `${b.variety_id}-${b.stage}`;
    const r = map.get(k) || {
      variety_id: b.variety_id,
      stage: b.stage,
      stock: 0,
      available: 0,
    };
    r.stock += Number(b.stock);
    r.available += Number(b.available ?? b.stock);
    map.set(k, r);
  }
  return [...map.values()];
});
const activeOrders = computed(
  () =>
    orders.value.filter((o) => !["COMPLETED", "CANCELLED"].includes(o.status))
      .length,
);
const preorderCount = computed(
  () =>
    orders.value.filter(
      (o) =>
        o.is_preorder && !["COMPLETED", "CANCELLED"].includes(o.status),
    ).length,
);
const visibleMaterials = computed(() =>
  state.value.materials.filter(
    (m: Row) => showHiddenMaterials.value || m.active,
  ),
);
const mockRows = [1, 2, "…", "N"];
const display = (rows: Row[]): Row[] =>
  isMock
    ? mockRows.map((n, i) => ({
        ...rows[i % Math.max(rows.length, 1)],
        _mock: n,
        id: rows[i % Math.max(rows.length, 1)]?.id ?? i,
      }))
    : rows;
watch(section, () => {
  moving.value = false;
  sub.value = 0;
  selected.value = null;
  loadReports();
});
onMounted(load);
const moving = ref(false),
  pickup = ref(""),
  planRows = ref<Row[]>([]);
const next: Record<string, string> = {
  CREATED: "CONFIRMED",
  CONFIRMED: "ASSEMBLING",
  ASSEMBLING: "ASSEMBLED",
  ASSEMBLED: "COMPLETED",
  DELIVERY_PENDING: "COMPLETED",
};
const verb: Record<string, string> = {
  CREATED: "Подтвердить заказ",
  CONFIRMED: "Начать сборку",
  ASSEMBLING: "Готов к выдаче",
  ASSEMBLED: "Завершить заказ",
  DELIVERY_PENDING: "Завершить заказ",
};
function cutLine(b?: Row) {
  return {
    variety_id:
      b?.variety_id || state.value.varieties.find((v: Row) => v.active)?.id,
    bush_id: b?.id || null,
    buds: 0,
    opened: 0,
  };
}
function cut(b?: Row) {
  open("cuts");
  resetForm({ cut_date: today(), rows: [cutLine(b)] });
}
const planTotal = computed(() =>
  planRows.value.reduce(
    (n, r) =>
      n +
      Number(entity("varieties", r.variety_id)?.unit_price || 0) * r.quantity,
    0,
  ),
);
function addPlan() {
  const v = state.value.varieties.find(
    (v: Row) => v.active && !planRows.value.some((r) => r.variety_id === v.id),
  );
  if (v) planRows.value.push({ variety_id: v.id, quantity: 1 });
}
function editOrder(r: Row) {
  open("order", r);
  form.actual = {};
  for (const item of r.items)
    for (const m of item.materials)
      form.actual[m.material_id] =
        (form.actual[m.material_id] || 0) + Number(m.quantity);
}
function openOrderById(id: number) {
  const order = orders.value.find((o) => o.id === id);
  if (order) editOrder(order);
}
function startPurchase(material: Row) {
  open("movement");
  form.material_id = material.id;
  form.operation_kind = "IN";
  form.quantity = Math.max(1, Number(material.need || 0));
  form.purchase_price = "";
  form.moved_on = today();
  form.comment = "Пополнение запаса";
}
function advance(status: string) {
  const patch: Row = { status };
  if (
    selected.value &&
    ["CREATED", "CONFIRMED"].includes(selected.value.status)
  )
    patch.paid_amount = Number(form.paid_amount || 0);
  if (selected.value?.status === "CREATED" && status !== "CANCELLED")
    patch.desired_date = form.desired_date;
  if (status === "ASSEMBLING") patch.actual = form.actual;
  patchOrder(patch);
}
function jumpStock() {
  location.assign("/admin/garden?stock=1");
}
onMounted(() => {
  if (route.query.stock) sub.value = 1;
});
</script>
<template>
  <div class="owner">
    <aside class="owner-aside">
      <p class="owner-aside-title">Панель хозяйства</p>
      <nav class="owner-nav" aria-label="Разделы панели">
        <RouterLink
          v-for="n in nav"
          :key="n[0]"
          :to="`/admin/${n[0]}`"
          :class="{ active: section === n[0] }"
          ><OwnerIcon :name="n[0]" />{{ n[1] }}</RouterLink
        >
      </nav>
    </aside>
    <section class="owner-main">
      <header class="owner-header">
        <div>
          <h1>{{ title }}</h1>
          <p>
            {{
              section === "dashboard"
                ? "Состояние хозяйства и ближайшие заказы"
                : section === "garden"
                  ? "Учёт кустов, срезки и остатков"
                  : section === "orders"
                    ? "Заказы покупателей и их выполнение"
                    : section === "assortment"
                      ? "Сорта, готовые букеты и материалы"
                      : section === "customers"
                        ? "Покупатели и программа лояльности"
                        : "Показатели продаж и хозяйства"
            }}
          </p>
        </div>
        <button
          v-if="section === 'orders'"
          class="owner-button"
          @click="open('manual')"
        >
          + Создать заказ</button
        ><button
          v-if="section === 'assortment' && sub === 1"
          class="owner-button"
          @click="open('template')"
        >
          + Добавить букет</button
        ><button
          v-if="section === 'assortment' && sub === 2"
          class="owner-button"
          @click="open('material')"
        >
          + Добавить материал</button
        ><button
          v-if="section === 'assortment' && sub === 3"
          class="owner-button"
          @click="open('movement')"
        >
          + Добавить движение</button
        ><button
          v-if="section === 'garden'"
          class="owner-button"
          @click="cut()"
        >
          Записать срезку
        </button>
      </header>
      <div v-if="error" class="owner-message" role="alert">
        {{ error }} <RouterLink v-if="!user" to="/login">Войти</RouterLink>
      </div>
      <div v-if="message" class="owner-message success" role="status">
        {{ message }}
      </div>
      <p v-if="loading">Загрузка…</p>
      <template v-else-if="user"
        ><nav v-if="tabs[section]" class="owner-tabs" :aria-label="title">
          <button
            v-for="(tab, index) in tabs[section]"
            :key="tab"
            :class="{ active: sub === index }"
            @click="
              sub = index;
              selected = null;
              moving = false;
            "
          >
            {{ tab }}
          </button>
        </nav>
        <template v-if="section === 'dashboard'"
          ><div class="owner-stats">
            <div class="owner-stat">
              <span>Доступно стеблей</span
              ><strong>{{
                stock.reduce((n: number, r: Row) => n + r.available, 0)
              }}</strong>
            </div>
            <div class="owner-stat">
              <span>Активных заказов</span><strong>{{ activeOrders }}</strong>
            </div>
            <div class="owner-stat">
              <span>Предзаказов</span><strong>{{ preorderCount }}</strong>
            </div>
            <div class="owner-stat">
              <span>Выручка за сезон</span
              ><strong>{{ money(plan?.actual) }}</strong>
            </div>
            <div class="owner-stat">
              <span>Выполнение плана</span
              ><strong>{{
                plan?.completion == null
                  ? "—"
                  : Number(plan.completion).toLocaleString("ru-RU") + " %"
              }}</strong>
            </div>
          </div>
          <div class="owner-actions quick">
            <button class="owner-button" @click="cut()">Записать срезку</button
            ><button
              class="owner-button owner-secondary"
              @click="open('manual')"
            >
              Создать заказ</button
            ><button class="owner-button owner-secondary" @click="jumpStock">
              Посмотреть остатки
            </button>
          </div>
          <div class="owner-card">
            <div class="owner-card-head">
              <h2>Ближайшие заказы</h2>
              <RouterLink class="owner-link" to="/admin/orders"
                >Все заказы →</RouterLink
              >
            </div>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>Заказ</th>
                    <th>Покупатель</th>
                    <th>Дата получения</th>
                    <th>Статус</th>
                    <th>Сумма</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="o in display(upcoming)" :key="o._mock || o.id">
                    <td>№ {{ o._mock || o.id }}</td>
                    <td>
                      {{
                        o._mock
                          ? "Покупатель " + o._mock
                          : o.recipient_name || "—"
                      }}
                    </td>
                    <td>{{ o._mock ? "ДД.ММ.ГГГГ" : date(o.desired_date) }}</td>
                    <td>
                      <span class="owner-badge">{{
                        o._mock ? "Статус" : label(o.status)
                      }}</span>
                    </td>
                    <td>{{ o._mock ? "Сумма" : money(o.total) }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!upcoming.length && !isMock" class="owner-empty">
                Ближайших заказов пока нет
              </p>
            </div>
          </div>
          <div class="owner-split">
            <div class="owner-card">
              <h2>Материалы к закупке</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>Материал</th>
                      <th>Остаток</th>
                      <th>Минимум</th>
                      <th>Нужно</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="m in state.purchases" :key="m.id">
                      <td>{{ m.name }}</td>
                      <td>{{ m.available }} {{ m.unit }}</td>
                      <td>{{ m.min_stock }} {{ m.unit }}</td>
                      <td>{{ Number(m.need).toFixed(2) }} {{ m.unit }}</td>
                      <td>
                        <button
                          class="owner-link"
                          @click="startPurchase(m)"
                        >
                          Пополнить
                        </button>
                      </td>
                    </tr>
                  </tbody>
                </table>
                <p v-if="!state.purchases.length" class="owner-empty">
                  Все материалы в наличии
                </p>
              </div>
            </div>
            <div class="owner-card">
              <h2>Проверка предзаказов</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>Заказ</th>
                      <th>Дата</th>
                      <th>Стеблей</th>
                      <th>Проверка</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="c in state.preorder_checks"
                      :key="c.order_id"
                      class="clickable"
                      @click="openOrderById(c.order_id)"
                    >
                      <td>№ {{ c.order_id }} · {{ c.recipient_name }}</td>
                      <td>{{ date(c.desired_date) }}</td>
                      <td>{{ c.quantity }}</td>
                      <td>
                        <span v-if="c.ready" class="owner-badge">Достаточно</span
                        ><span v-else class="error"
                          >Не хватает: {{ c.missing.join("; ") }}</span
                        >
                      </td>
                    </tr>
                  </tbody>
                </table>
                <p v-if="!state.preorder_checks.length" class="owner-empty">
                  Предзаказов на проверку нет
                </p>
              </div>
            </div>
          </div></template
        >
        <template v-else-if="section === 'garden'"
          ><template v-if="sub === 0"
            ><div class="owner-split">
              <div class="owner-card">
                <div class="owner-card-head">
                  <h2>Карта сада</h2>
                  <button class="owner-link" @click="open('plot')">
                    + Участок</button
                  ><button
                    class="owner-button owner-secondary"
                    @click="
                      selected = null;
                      moving = false;
                      message = 'Нажмите на свободное место на карте';
                    "
                  >
                    + Посадить куст
                  </button>
                </div>
                <p class="owner-muted">
                  {{
                    moving
                      ? "Выберите новое место на карте"
                      : "Нажмите на куст или на свободное место внутри участка"
                  }}
                </p>
                <div class="owner-map-tools">
                  <button
                    type="button"
                    class="owner-link"
                    :disabled="mapZoom <= 1"
                    @click="mapZoom = Math.max(1, mapZoom - 0.25)"
                  >
                    −
                  </button>
                  <span class="owner-muted"
                    >{{ Math.round(mapZoom * 100) }}%</span
                  >
                  <button
                    type="button"
                    class="owner-link"
                    :disabled="mapZoom >= 2.5"
                    @click="mapZoom = Math.min(2.5, mapZoom + 0.25)"
                  >
                    +
                  </button>
                  <button
                    type="button"
                    class="owner-link"
                    @click="mapZoom = 1"
                  >
                    Сброс
                  </button>
                </div>
                <div class="map-scroll">
                  <div
                    class="owner-map"
                    :style="{
                      width: `${mapZoom * 100}%`,
                      minWidth: `${570 * mapZoom}px`,
                    }"
                    @click="mapClick"
                  >
                    <img
                      class="owner-map-image"
                      src="/assets/garden-map.webp"
                      alt="План сада"
                      draggable="false"
                    />
                    <svg
                      class="owner-map-overlay"
                      viewBox="0 0 1 1"
                      preserveAspectRatio="none"
                      aria-hidden="true"
                    >
                      <polygon
                        v-for="p in state.plots.filter(
                          (x: Row) => plotPolygon(x.points).length >= 3,
                        )"
                        :key="`plot-${p.id}`"
                        :points="svgPoints(plotPolygon(p.points))"
                        :stroke="plotColor(p)"
                        :fill="plotColor(p)"
                      />
                    </svg>
                    <button
                      v-for="b in state.bushes.filter((x: Row) => x.is_active)"
                      :key="b.id"
                      class="owner-bush"
                      :class="{
                        selected: selected?.id === b.id,
                        removed: !b.is_active,
                        'cut-partial': b.cut_status === 'PARTIAL',
                        'cut-done': b.cut_status === 'DONE',
                      }"
                      :style="{
                        left: `${Number(b.x_norm) * 100}%`,
                        top: `${Number(b.y_norm) * 100}%`,
                      }"
                      :aria-label="`Куст ${b.code}, ${vname(b.variety_id)}`"
                      @click.stop="selectedBush({ ...b })"
                      :title="vname(b.variety_id) + ' · ' + b.code"
                    ></button>
                  </div>
                </div>
                <p class="owner-muted">
                  Срезка: не тронут —
                  {{ bushStatusCount('NONE') }} · частично —
                  {{ bushStatusCount('PARTIAL') }} · завершён —
                  {{ bushStatusCount('DONE') }}
                </p>
              </div>
              <div class="owner-card">
                <template v-if="selected"
                  ><h2>Куст {{ selected.code }}</h2>
                  <p class="owner-muted">
                    <img
                      class="mini-flower"
                      v-if="entity('varieties', selected.variety_id)?.photo_url"
                      :src="entity('varieties', selected.variety_id)?.photo_url"
                      alt=""
                    />{{
                      entity("varieties", selected.variety_id)?.color_group
                    }}
                    <span v-if="selected.planted_year">
                      · Возраст, лет —
                      {{ currentYear - selected.planted_year }}</span
                    >
                  </p>
                  <form class="owner-form" @submit.prevent="saveBush">
                    <label class="wide"
                      >Сорт<select v-model="selected.variety_id">
                        <option
                          v-for="v in state.varieties"
                          :key="v.id"
                          :value="v.id"
                        >
                          {{ v.name }}
                        </option>
                      </select></label
                    ><label
                      >Участок<select v-model="selected.plot_id">
                        <option
                          v-for="p in state.plots"
                          :key="p.id"
                          :value="p.id"
                        >
                          {{ p.name || p.code }}
                        </option>
                      </select></label
                    ><label
                      >Год посадки<input
                        type="number"
                        min="1800"
                        :max="currentYear"
                        v-model.number="selected.planted_year"
                        placeholder="Неизвестен" /></label
                    ><label
                      >Статус<select v-model="selected.is_active">
                        <option :value="true">Активен</option>
                        <option :value="false">Удалён</option>
                      </select></label
                    ><label
                      >Срезка<select v-model="selected.cut_status">
                        <option value="NONE">Не тронут</option>
                        <option value="PARTIAL">Частично</option>
                        <option value="DONE">Завершён</option>
                      </select></label
                    >
                    <div class="wide">
                      <button
                        class="owner-button owner-secondary"
                        :disabled="busy"
                      >
                        Сохранить куст
                      </button>
                      <button
                        type="button"
                        class="owner-link"
                        @click="moving = true"
                      >
                        Пересадить
                      </button>
                    </div>
                  </form>
                  <hr />
                  <h3>Срезка</h3>
                  <button class="owner-button" @click="cut(selected)">
                    Срезка с куста
                  </button></template
                ><template v-else
                  ><h2>Карточка куста</h2>
                  <p class="owner-muted">
                    Выберите куст на карте, чтобы изменить сведения или
                    зарегистрировать срезку.
                  </p></template
                >
              </div>
            </div></template
          >
          <template v-else-if="sub === 1"
            ><div class="owner-card">
              <h2>Остатки по сортам</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>№</th>
                      <th>Сорт</th>
                      <th>Стадия</th>
                      <th>На хранении</th>
                      <th>Доступно</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="(r, i) in display(stock)" :key="r._mock || i">
                      <td>{{ r._mock || i + 1 }}</td>
                      <td>
                        {{ r._mock ? "Сорт " + r._mock : vname(r.variety_id) }}
                      </td>
                      <td>{{ r._mock ? "Стадия" : label(r.stage) }}</td>
                      <td>{{ r._mock ? "Количество" : r.stock }}</td>
                      <td>{{ r._mock ? "Количество" : r.available }}</td>
                      <td>
                        <div class="owner-row-actions">
                          <button
                            class="owner-link"
                            :disabled="!r._mock && Number(r.stock) <= 0"
                            @click="startWriteOff(r)"
                          >
                            Списать
                          </button>
                          <button
                            v-if="r.stage === 'BUD' || r._mock"
                            class="owner-link"
                            :disabled="!r._mock && Number(r.stock) <= 0"
                            @click="startOpening(r)"
                          >
                            Раскрылись
                          </button>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
            <div class="owner-card">
              <h2>Партии срезки</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>№</th>
                      <th>Сорт</th>
                      <th>Стадия</th>
                      <th>Дата</th>
                      <th>Остаток</th>
                      <th>Пригодна до</th>
                      <th>Приоритет</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="(r, i) in display(state.batches)"
                      :key="r._mock || i"
                    >
                      <td>{{ r._mock || i + 1 }}</td>
                      <td>
                        {{ r._mock ? "Сорт " + r._mock : vname(r.variety_id) }}
                      </td>
                      <td>{{ r._mock ? "Стадия" : label(r.stage) }}</td>
                      <td>{{ r._mock ? "ДД.ММ.ГГГГ" : date(r.cut_date) }}</td>
                      <td>{{ r._mock ? "Количество" : r.stock }}</td>
                      <td>
                        <template v-if="r._mock">ДД.ММ.ГГГГ</template
                        ><template v-else-if="r.expires_on">
                          {{ date(r.expires_on) }}
                          <span
                            v-if="
                              r.expires_on < today()
                            "
                            class="error"
                            >истёк</span
                          >
                        </template>
                        <template v-else>—</template>
                      </td>
                      <td>
                        {{
                          r._mock
                            ? "Да"
                            : r.priority
                              ? "В первую очередь"
                              : "—"
                        }}
                      </td>
                      <td>
                        <div class="owner-row-actions">
                          <button
                            class="owner-link"
                            :disabled="!r._mock && Number(r.stock) <= 0"
                            @click="startWriteOff(r)"
                          >
                            Списать
                          </button>
                          <button
                            v-if="r.stage === 'BUD' || r._mock"
                            class="owner-link"
                            :disabled="!r._mock && Number(r.stock) <= 0"
                            @click="startOpening(r)"
                          >
                            Раскрылись
                          </button>
                          <button
                            class="owner-link"
                            @click="open('batch', r)"
                          >
                            Срок
                          </button>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div></template
          >
          <template v-else-if="sub === 2"
            ><div class="owner-card">
              <h2>Журнал срезки</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>№</th>
                      <th>Дата</th>
                      <th>Сорт</th>
                      <th>Куст</th>
                      <th>Стадия</th>
                      <th>Срезано</th>
                      <th>Остаток</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="(r, i) in display(state.batches)"
                      :key="r._mock || i"
                    >
                      <td>{{ r._mock || i + 1 }}</td>
                      <td>{{ r._mock ? "ДД.ММ.ГГГГ" : date(r.cut_date) }}</td>
                      <td>
                        {{ r._mock ? "Сорт " + r._mock : vname(r.variety_id) }}
                      </td>
                      <td>
                        {{
                          r._mock
                            ? "Куст"
                            : entity("bushes", r.bush_id)?.code || "—"
                        }}
                      </td>
                      <td>{{ r._mock ? "Стадия" : label(r.stage) }}</td>
                      <td>{{ r._mock ? "Количество" : r.initial_qty }}</td>
                      <td>{{ r._mock ? "Количество" : r.stock }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div></template
          ></template
        >
        <template v-else-if="section === 'assortment' && sub === 0"
          ><div class="owner-card">
            <div class="owner-card-head">
              <h2>Сорта и цены</h2>
              <button class="owner-button" @click="open('variety')">
                + Добавить сорт
              </button>
            </div>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>Сорт</th>
                    <th>Цветовая группа</th>
                    <th>Цена за стебель</th>
                    <th>Приоритет</th>
                    <th>Статус</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in state.varieties" :key="r.id">
                    <td>{{ r.name }}</td>
                    <td>{{ r.color_group }}</td>
                    <td>{{ money(r.unit_price) }}</td>
                    <td>{{ r.priority ? "Да" : "Нет" }}</td>
                    <td>{{ r.active ? "Активен" : "Скрыт" }}</td>
                    <td>
                      <button class="owner-link" @click="open('variety', r)">
                        Изменить
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div></template
        >
        <template v-else-if="section === 'orders'"
          ><div class="owner-card">
            <div class="owner-card-head">
              <h2>{{ tabs.orders?.[sub] }}</h2>
              <label>Получение <DateInput v-model="pickup" /></label>
            </div>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>№</th>
                    <th>Покупатель</th>
                    <th>Получение</th>
                    <th>Дата</th>
                    <th>Статус</th>
                    <th>Оплата</th>
                    <th>Сумма</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(r, i) in display(visibleOrders)"
                    :key="r._mock || i"
                  >
                    <td>{{ r._mock || r.id }}</td>
                    <td>
                      {{
                        r._mock
                          ? "Покупатель " + r._mock
                          : r.recipient_name || "—"
                      }}
                    </td>
                    <td>{{ r._mock ? "Способ" : label(r.fulfillment) }}</td>
                    <td>{{ r._mock ? "ДД.ММ.ГГГГ" : date(r.desired_date) }}</td>
                    <td>
                      <span class="owner-badge">{{
                        r._mock ? "Статус" : label(r.status)
                      }}</span
                      ><span v-if="!r._mock && r.missing?.length" class="error">
                        Не хватает цветов</span
                      >
                    </td>
                    <td>
                      {{
                        r._mock
                          ? "Статус"
                          : r.is_paid
                            ? "Оплачен"
                            : Number(r.paid_amount) > 0
                              ? `Получено ${money(r.paid_amount)}`
                              : "Не оплачен"
                      }}
                    </td>
                    <td>{{ r._mock ? "Сумма" : money(r.total) }}</td>
                    <td>
                      <button class="owner-link" @click="editOrder(r)">
                        Открыть
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!visibleOrders.length && !isMock" class="owner-empty">
                Заказов в этом разделе пока нет
              </p>
            </div>
          </div></template
        >
        <template v-else-if="section === 'assortment' && sub === 1"
          ><div class="owner-card">
            <h2>Готовые букеты</h2>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>Название</th>
                    <th>Состав</th>
                    <th>Стеблей</th>
                    <th>Цена</th>
                    <th>Наличие</th>
                    <th>Публикация</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in state.templates" :key="r.id">
                    <td>{{ r.name }}</td>
                    <td>
                      {{
                        r.flowers
                          ?.map(
                            (f: Row) =>
                              `${vname(f.variety_id)} × ${f.quantity}`,
                          )
                          .join(", ") || "—"
                      }}
                    </td>
                    <td>
                      {{
                        r.flowers?.reduce(
                          (n: number, f: Row) => n + Number(f.quantity),
                          0,
                        ) || 0
                      }}
                    </td>
                    <td>{{ money(r.price) }}</td>
                    <td>
                      <span v-if="r.available" class="owner-badge">В наличии</span
                      ><span v-else class="error">Нет в наличии</span>
                    </td>
                    <td>{{ r.published ? "Опубликован" : "Черновик" }}</td>
                    <td>
                      <button class="owner-link" @click="open('template', r)">
                        Изменить
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!state.templates.length" class="owner-empty">
                Готовых букетов пока нет
              </p>
            </div>
          </div></template
        >
        <template v-else-if="section === 'assortment' && sub === 2"
          ><div class="owner-card">
            <div class="owner-card-head">
              <h2>Материалы</h2>
              <label class="owner-toggle"
                ><input
                  type="checkbox"
                  v-model="showHiddenMaterials"
                />
                Показать скрытые</label
              >
            </div>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>№</th>
                    <th>Название</th>
                    <th>Вид</th>
                    <th>Цвет</th>
                    <th>Ед.</th>
                    <th>Цена</th>
                    <th>Остаток</th>
                    <th>Минимум</th>
                    <th>В заказах</th>
                    <th>Статус</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(r, i) in display(visibleMaterials)"
                    :key="r._mock || i"
                  >
                    <td>{{ r._mock || i + 1 }}</td>
                    <td>{{ r._mock ? "Материал " + r._mock : r.name }}</td>
                    <td>{{ r._mock ? "Вид" : label(r.kind) }}</td>
                    <td>
                      <span v-if="r._mock">Цвет</span
                      ><span
                        v-else
                        class="color-chip"
                        :style="{ background: r.color }"
                      ></span>
                    </td>
                    <td>{{ r._mock ? "Ед." : r.unit }}</td>
                    <td>{{ r._mock ? "Цена" : money(r.unit_price) }}</td>
                    <td>{{ r._mock ? "Количество" : r.stock }}</td>
                    <td>{{ r._mock ? "Минимум" : r.min_stock }}</td>
                    <td>{{ r._mock ? "Резерв" : (r.reserved ?? 0) }}</td>
                    <td>
                      <span
                        v-if="
                          !r._mock &&
                          Number(r.min_stock) > 0 &&
                          Number(r.available) < Number(r.min_stock)
                        "
                        class="error"
                        >К закупке</span
                      >
                      <template v-else>{{
                        r._mock ? "Статус" : r.active ? "Активен" : "Скрыт"
                      }}</template>
                    </td>
                    <td>
                      <div class="owner-row-actions">
                        <button
                          class="owner-link"
                          @click="open('material', r)"
                        >
                          Изменить
                        </button>
                        <button
                          class="owner-link"
                          @click="startPurchase(r)"
                        >
                          Пополнить
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
              <p
                v-if="!isMock && !visibleMaterials.length"
                class="owner-empty"
              >
                Материалов пока нет
              </p>
            </div>
          </div></template
        >
        <template v-else-if="section === 'assortment' && sub === 3"
          ><div class="owner-card">
            <h2>Движение материалов</h2>
            <p class="owner-muted">
              Поступление увеличивает остаток, расход уменьшает его. Свободный
              остаток занят заказами, поэтому списать больше доступного нельзя.
            </p>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>№</th>
                    <th>Дата</th>
                    <th>Материал</th>
                    <th>Операция</th>
                    <th>Количество</th>
                    <th>Комментарий</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(r, i) in display(state.movements)"
                    :key="r._mock || i"
                  >
                    <td>{{ r._mock || i + 1 }}</td>
                    <td>{{ r._mock ? "ДД.ММ.ГГГГ" : date(r.moved_on) }}</td>
                    <td>
                      {{
                        r._mock ? "Материал " + r._mock : mname(r.material_id)
                      }}
                    </td>
                    <td>
                      {{ r._mock ? "Операция" : label(r.operation_kind) }}
                    </td>
                    <td>
                      <template v-if="r._mock">Количество</template>
                      <template v-else
                        >{{ r.operation_kind === "IN" ? "+" : "−"
                        }}{{ r.quantity }}</template
                      >
                    </td>
                    <td>{{ r._mock ? "Комментарий" : r.comment || "—" }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!isMock && !state.movements.length" class="owner-empty">
                Движений пока нет
              </p>
            </div>
          </div></template
        >
        <template v-else-if="section === 'assortment' && sub === 4"
          ><div class="owner-card">
            <h2>Нормы расхода</h2>
            <p class="owner-muted">
              Количество материала, закладываемое в один букет. При сборке
              расход можно уточнить, цена заказа не меняется.
            </p>
            <div class="owner-table-wrap">
              <table class="owner-table">
                <thead>
                  <tr>
                    <th>Материал</th>
                    <th>Вид</th>
                    <th>Единица</th>
                    <th>На букет</th>
                    <th>Остаток</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="m in state.materials" :key="m.id">
                    <td>{{ m.name }}</td>
                    <td>{{ label(m.kind) }}</td>
                    <td>{{ m.unit }}</td>
                    <td>{{ m.per_bouquet }}</td>
                    <td>{{ m.stock }}</td>
                    <td>
                      <button
                        class="owner-link"
                        @click="open('material', m)"
                      >
                        Изменить
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div></template
        >
        <template v-else-if="section === 'customers'"
          ><div class="owner-card">
            <div class="owner-card-head">
              <h2>{{ tabs.customers?.[sub] }}</h2>
              <button
                v-if="sub === 1"
                class="owner-button"
                @click="open('loyalty')"
              >
                + Добавить правило</button
              ><button
                v-if="sub === 0"
                class="owner-button"
                @click="open('customer')"
              >
                + Добавить клиента
              </button>
            </div>
            <div class="owner-table-wrap">
              <table v-if="sub === 0" class="owner-table">
                <thead>
                  <tr>
                    <th>№</th>
                    <th>Имя</th>
                    <th>Телефон</th>
                    <th>Выполненных оплаченных заказов</th>
                    <th>Сумма покупок</th>
                    <th>Скидка</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(r, i) in display(state.customers)"
                    :key="r._mock || i"
                  >
                    <td>{{ r._mock || i + 1 }}</td>
                    <td>{{ r._mock ? "Покупатель " + r._mock : r.name }}</td>
                    <td>{{ r._mock ? "Телефон" : r.phone }}</td>
                    <td>{{ r._mock ? "Количество" : r.paid_orders }}</td>
                    <td>{{ r._mock ? "Сумма" : money(r.total) }}</td>
                    <td>
                      {{ r._mock ? "Процент" : Number(r.discount) + " %" }}
                    </td>
                    <td>
                      <button class="owner-link" @click="open('client', r)">
                        История
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <table v-else class="owner-table">
                <thead>
                  <tr>
                    <th>От оплаченных заказов</th>
                    <th>Скидка на цветы</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in state.loyalty" :key="r.id">
                    <td>{{ r.min_orders }}</td>
                    <td>{{ r.discount_percent }} %</td>
                    <td>
                      <button class="owner-link" @click="open('loyalty', r)">
                        Изменить
                      </button>
                      ·
                      <button
                        class="owner-link"
                        @click="action(`/admin/loyalty/${r.id}`, {}, 'DELETE')"
                      >
                        Удалить
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div></template
        >
        <template v-else-if="section === 'reports'"
          ><template v-if="sub === 0"
            ><div class="owner-card">
              <h2>План выручки</h2>
              <form class="owner-form" @submit.prevent="savePlan">
                <label
                  >Год<input
                    v-model.number="planForm.year"
                    type="number"
                    @change="loadReports"
                    min="2000"
                    max="2100"
                    required /></label
                ><label v-if="!planRows.length"
                  >Плановая выручка, ₽<input
                    v-model.number="planForm.planned_revenue"
                    type="number"
                    min="0.01"
                    step="0.01"
                    required /></label
                ><label
                  >Начало периода<DateInput
                    v-model="planForm.start_date"
                    required /></label
                ><label
                  >Конец периода<DateInput v-model="planForm.end_date" required
                /></label>
                <div class="wide">
                  <h3>Объём продаж по сортам</h3>
                  <p class="owner-muted">
                    Задайте общую сумму или добавьте сорта для расчёта по
                    текущим ценам.
                  </p>
                  <div class="line" v-for="(r, i) in planRows" :key="i">
                    <select aria-label="Сорт" v-model="r.variety_id">
                      <option
                        v-for="v in state.varieties"
                        :key="v.id"
                        :value="v.id"
                      >
                        {{ v.name }}
                      </option></select
                    ><input
                      aria-label="План стеблей"
                      v-model.number="r.quantity"
                      type="number"
                      min="1"
                      required
                    /><span
                      >{{
                        money(entity("varieties", r.variety_id)?.unit_price)
                      }}
                      / шт.</span
                    ><button
                      type="button"
                      class="owner-link"
                      @click="planRows.splice(i, 1)"
                    >
                      Убрать
                    </button>
                  </div>
                  <button type="button" class="owner-link" @click="addPlan">
                    + Добавить сорт
                  </button>
                  <p v-if="planRows.length">
                    При сохранении — {{ money(planTotal) }}. Сохранённый план —
                    {{ money(plan?.planned_revenue) }}.
                  </p>
                </div>
                <div class="wide">
                  <button
                    class="owner-button"
                    :disabled="
                      busy || readingPlan || plan?.year !== planForm.year
                    "
                  >
                    Сохранить план
                  </button>
                </div>
              </form>
            </div>
            <div class="owner-card">
              <h2>История планов</h2>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>Сохранён</th>
                      <th>Период</th>
                      <th>План выручки</th>
                      <th>Строк</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="v in planHistory" :key="v.id">
                      <td>
                        {{
                          new Date(v.saved_at).toLocaleString("ru-RU", {
                            dateStyle: "short",
                            timeStyle: "short",
                          })
                        }}
                      </td>
                      <td>
                        {{ date(v.start_date) }} – {{ date(v.end_date) }}
                      </td>
                      <td>{{ money(v.planned_revenue) }}</td>
                      <td>{{ v.lines?.length || 0 }}</td>
                    </tr>
                  </tbody>
                </table>
                <p v-if="!planHistory.length" class="owner-empty">
                  История появится после сохранения плана
                </p>
              </div>
            </div></template
          ><template v-else-if="sub === 1"
            ><div class="owner-card">
              <h2>План и факт</h2>
              <p>{{ date(plan?.start_date) }} – {{ date(plan?.end_date) }}</p>
              <div class="owner-table-wrap">
                <table class="owner-table">
                  <thead>
                    <tr>
                      <th>План</th>
                      <th>Факт</th>
                      <th>Отклонение</th>
                      <th>Выполнение</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>
                        {{ isMock ? "Сумма" : money(plan?.planned_revenue) }}
                      </td>
                      <td>{{ isMock ? "Сумма" : money(plan?.actual) }}</td>
                      <td>{{ isMock ? "Сумма" : money(plan?.deviation) }}</td>
                      <td>
                        {{
                          isMock
                            ? "Процент"
                            : plan?.completion == null
                              ? "—"
                              : Number(plan.completion).toLocaleString(
                                  "ru-RU",
                                  { maximumFractionDigits: 2 },
                                ) + " %"
                        }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <h3 style="margin-top: 24px">Динамика выручки</h3>
              <RevenueChart :series="plan?.dynamics || []" /></div
          ></template>
          <template v-else
            ><div class="owner-card">
              <h2>Период отчёта</h2>
              <form class="owner-form" @submit.prevent="preview">
                <label
                  >С<DateInput v-model="period.start_date" required /></label
                ><label
                  >По<DateInput v-model="period.end_date" required
                /></label>
                <div class="wide owner-actions">
                  <button class="owner-button">Сформировать отчёт</button
                  ><a
                    class="owner-button owner-secondary"
                    :href="`/api/v1/admin/report.pdf?start_date=${report?.start_date}&end_date=${report?.end_date}`"
                    target="_blank"
                    >Скачать PDF</a
                  ><a
                    class="owner-button owner-secondary"
                    :href="`/api/v1/admin/report.xlsx?start_date=${report?.start_date}&end_date=${report?.end_date}`"
                    >Скачать XLSX</a
                  >
                </div>
              </form>
            </div>
            <div class="owner-card">
              <h2>Предпросмотр отчёта</h2>
              <div class="owner-stats">
                <div class="owner-stat">
                  <span>Выручка</span
                  ><strong>{{
                    isMock ? "Сумма" : money(report?.revenue)
                  }}</strong>
                </div>
                <div class="owner-stat">
                  <span>Оплаченные заказы</span
                  ><strong>{{ isMock ? "N" : (report?.orders ?? 0) }}</strong>
                </div>
                <div class="owner-stat">
                  <span>Средний чек</span
                  ><strong>{{
                    isMock ? "Сумма" : money(report?.average_check)
                  }}</strong>
                </div>
              </div>
              <p>
                Срезано — {{ isMock ? "N" : report?.cut }} · Продано —
                {{ isMock ? "N" : report?.sold }} · Списано —
                {{ isMock ? "N" : report?.written_off }} · Потери —
                {{
                  isMock
                    ? "Процент"
                    : report?.loss_percent == null
                      ? "—"
                      : report.loss_percent + " %"
                }}
              </p>
              <div class="owner-tabs owner-report-tabs">
                <button
                  v-for="tab in [
                    ['sales', 'Продажи'],
                    ['varieties', 'Сорта'],
                    ['plots', 'Урожайность'],
                    ['materials', 'Материалы'],
                    ['customers', 'Клиенты'],
                  ]"
                  :key="tab[0]"
                  :class="{ active: reportView === tab[0] }"
                  @click="reportView = tab[0]"
                >
                  {{ tab[1] }}
                </button>
              </div>
              <template v-if="reportView === 'sales'">
                <h3>Динамика продаж за период</h3>
                <RevenueChart :series="report?.dynamics || []" />
              </template>
              <template v-else-if="reportView === 'varieties'">
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>№</th>
                        <th>Сорт</th>
                        <th>Продано</th>
                        <th>Срезано</th>
                        <th>Списано</th>
                        <th>Выручка</th>
                        <th>Доля</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(r, i) in display(report?.rows || [])"
                        :key="r._mock || i"
                      >
                        <td>{{ r._mock || i + 1 }}</td>
                        <td>{{ r._mock ? "Сорт " + r._mock : r.name }}</td>
                        <td>{{ r._mock ? "Количество" : r.sold }}</td>
                        <td>{{ r._mock ? "Количество" : r.cut }}</td>
                        <td>{{ r._mock ? "Количество" : r.written_off }}</td>
                        <td>{{ r._mock ? "Сумма" : money(r.revenue) }}</td>
                        <td>
                          {{ r._mock ? "Процент" : Number(r.share) + " %" }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </template>
              <template v-else-if="reportView === 'plots'">
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>Участок</th>
                        <th>Кустов</th>
                        <th>Срезано, шт.</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="p in report?.plots || []" :key="p.name">
                        <td>{{ p.name }}</td>
                        <td>{{ p.bushes }}</td>
                        <td>{{ p.cut }}</td>
                      </tr>
                    </tbody>
                  </table>
                  <p v-if="!(report?.plots || []).length" class="owner-empty">
                    Нет данных по участкам
                  </p>
                </div>
              </template>
              <template v-else-if="reportView === 'materials'">
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>№</th>
                        <th>Материал</th>
                        <th>Единица</th>
                        <th>Количество</th>
                        <th>Стоимость</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(r, i) in display(report?.materials || [])"
                        :key="r._mock || i"
                      >
                        <td>{{ r._mock || i + 1 }}</td>
                        <td>
                          {{ r._mock ? "Материал " + r._mock : r.name }}
                        </td>
                        <td>{{ r._mock ? "Ед." : r.unit }}</td>
                        <td>{{ r._mock ? "Количество" : r.quantity }}</td>
                        <td>{{ r._mock ? "Сумма" : money(r.cost) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </template>
              <template v-else>
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>Покупатель</th>
                        <th>Заказов</th>
                        <th>Сумма</th>
                        <th>Повторный</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="c in report?.customers || []"
                        :key="c.name"
                      >
                        <td>{{ c.name }}</td>
                        <td>{{ c.orders }}</td>
                        <td>{{ money(c.total) }}</td>
                        <td>{{ c.repeat ? "Да" : "Нет" }}</td>
                      </tr>
                    </tbody>
                  </table>
                  <p
                    v-if="!(report?.customers || []).length"
                    class="owner-empty"
                  >
                    За период покупок нет
                  </p>
                </div>
              </template>
              <template v-if="report?.plan"
                ><h3 style="margin-top: 24px">
                  План-факт сезона {{ report.plan.year }}
                </h3>
                <p class="owner-muted">
                  {{ date(report.plan.start_date) }} –
                  {{ date(report.plan.end_date) }}
                </p>
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>План</th>
                        <th>Факт</th>
                        <th>Отклонение</th>
                        <th>Выполнение</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>{{ money(report.plan.planned_revenue) }}</td>
                        <td>{{ money(report.plan.actual) }}</td>
                        <td>{{ money(report.plan.deviation) }}</td>
                        <td>
                          {{
                            report.plan.completion == null
                              ? "—"
                              : Number(report.plan.completion).toLocaleString(
                                  "ru-RU",
                                  { maximumFractionDigits: 2 },
                                ) + " %"
                          }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <h3 style="margin-top: 20px">План-факт по месяцам</h3>
                <div class="owner-table-wrap">
                  <table class="owner-table">
                    <thead>
                      <tr>
                        <th>Месяц</th>
                        <th>План</th>
                        <th>Факт</th>
                        <th>Выполнение</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="m in report.plan.monthly || []"
                        :key="m.month"
                      >
                        <td>{{ m.month }}</td>
                        <td>{{ money(m.plan) }}</td>
                        <td>{{ money(m.actual) }}</td>
                        <td>
                          {{
                            m.completion == null
                              ? "—"
                              : Number(m.completion).toLocaleString("ru-RU", {
                                  maximumFractionDigits: 2,
                                }) + " %"
                          }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <h3 style="margin-top: 24px">Динамика выручки</h3>
                <RevenueChart :series="report.plan.dynamics || []" /></template
              >
            </div></template
          ></template
        >
      </template>
    </section>
    <div v-if="modal" class="owner-modal-backdrop" @click.self="close">
      <div class="owner-modal" role="dialog" aria-modal="true">
        <div class="owner-modal-head">
          <h2>
            {{
              (
                {
                  plot: "Участки сада",
                  client: "История заказов",
                  customer: "Клиент",
                  batch: "Партия срезки",
                  cuts: "Срезка по сортам",
                  opening: "Изменение стадии",
                  variety: "Карточка сорта",
                  material: "Материал",
                  template: "Редактор букета",
                  loyalty: "Правило скидки",
                  manual: "Новый заказ",
                  writeoff: "Списание цветов",
                  movement: "Движение материала",
                  plant: "Посадить куст",
                  order: "Карточка заказа",
                } as Row
              )[modal]
            }}
          </h2>
          <button class="owner-close" aria-label="Закрыть" @click="close">
            ×
          </button>
        </div>
        <div v-if="error" class="owner-message" role="alert">{{ error }}</div>
        <form
          v-if="modal === 'variety'"
          class="owner-form"
          @submit.prevent="saveResource('varieties', 'variety')"
        >
          <label>Название<input v-model="form.name" required /></label
          ><label
            >Цветовая группа<input v-model="form.color_group" required /></label
          ><label
            >Цена за стебель, ₽<input
              v-model.number="form.unit_price"
              type="number"
              min="0"
              step="0.01"
              required /></label
          ><label
            >Ожидаемая срезка<DateInput v-model="form.expected_on" /></label
          ><label
            >Ожидается бутонов<input
              type="number"
              min="0"
              v-model.number="form.expected_buds" /></label
          ><label
            >Ожидается раскрытых<input
              type="number"
              min="0"
              v-model.number="form.expected_open" /></label
          ><label class="wide"
            >Описание<textarea v-model="form.description"></textarea>
          </label>
          <div class="wide">
            <PhotoUpload @change="upload" /><img
              v-if="form.photo_url"
              :src="form.photo_url"
              alt="Фото сорта"
              style="
                width: 75px;
                height: 75px;
                object-fit: cover;
                margin-top: 8px;
              "
            />
          </div>
          <label
            ><span
              ><input v-model="form.priority" type="checkbox" /> Приоритетный
              сорт</span
            ></label
          ><label
            ><span
              ><input v-model="form.active" type="checkbox" /> Активен</span
            ></label
          >
          <div class="wide">
            <button class="owner-button" :disabled="busy">Сохранить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'material'"
          class="owner-form"
          @submit.prevent="saveResource('materials', 'material')"
        >
          <label>Название<input v-model="form.name" required /></label
          ><label
            >Вид<input v-model="form.kind" list="kinds" required /><datalist
              id="kinds"
            >
              <option
                v-for="m in state.materials"
                :value="label(m.kind)"
              /></datalist></label
          ><label
            >В конструкторе<select v-model="form.category">
              <option value="RIBBON">Лента</option>
              <option value="PAPER">Бумага</option>
              <option value="FILM">Плёнка</option>
              <option value="OTHER">Без визуализации</option>
            </select></label
          ><label>Цвет<input type="color" v-model="form.color" /></label
          ><label
            >На букет<input
              type="number"
              min="0.001"
              step="0.001"
              v-model.number="form.per_bouquet"
              required /></label
          ><label>Единица<input v-model="form.unit" required /></label
          ><label
            >Цена продажи, ₽<input
              v-model.number="form.unit_price"
              type="number"
              min="0"
              step="0.01"
              required /></label
          ><label
            >Минимальный запас<input
              v-model.number="form.min_stock"
              type="number"
              min="0"
              step="0.001" /></label
          ><label v-if="!selected"
            >Начальный остаток<input
              v-model.number="form.stock"
              type="number"
              min="0"
              step="0.01"
              required
          /></label>
          <p v-else class="owner-muted">
            Остаток изменяется в разделе
            <button
              type="button"
              class="owner-link"
              @click="
                close();
                sub = 3;
              "
            >
              «Движение»</button
            >.
          </p>
          <label
            ><span
              ><input v-model="form.active" type="checkbox" /> Активен</span
            ></label
          >
          <div class="wide">
            <button class="owner-button" :disabled="busy">Сохранить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'template'"
          class="owner-form"
          @submit.prevent="saveResource('templates', 'template')"
        >
          <label>Название<input v-model="form.name" required /></label
          ><label
            ><span
              ><input v-model="form.published" type="checkbox" />
              Опубликован</span
            ></label
          ><label class="wide"
            >Описание<textarea v-model="form.description"></textarea>
          </label>
          <div class="wide">
            <PhotoUpload @change="upload" /><img
              v-if="form.photo_url"
              :src="form.photo_url"
              alt="Фото букета"
              style="
                width: 75px;
                height: 75px;
                object-fit: cover;
                margin-top: 8px;
              "
            />
          </div>
          <BouquetComposition
            :form="form"
            :varieties="state.varieties"
            :materials="state.materials"
          />
          <div class="wide">
            <button class="owner-button" :disabled="busy">
              Сохранить букет
            </button>
          </div>
        </form>
        <form
          v-else-if="modal === 'loyalty'"
          class="owner-form"
          @submit.prevent="saveResource('loyalty', 'loyalty')"
        >
          <label
            >Число оплаченных выполненных заказов<input
              v-model.number="form.min_orders"
              type="number"
              min="0"
              required /></label
          ><label
            >Скидка на цветы, %<input
              v-model.number="form.discount_percent"
              type="number"
              min="0"
              max="100"
              step="0.01"
              required
          /></label>
          <div class="wide">
            <button class="owner-button" :disabled="busy">Сохранить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'plant'"
          class="owner-form"
          @submit.prevent="
            action(
              '/admin/bushes',
              { ...form, planted_year: form.planted_year || null },
              'POST',
              close,
            )
          "
        >
          <label
            >Сорт<select v-model="form.variety_id" required>
              <option v-for="v in state.varieties" :key="v.id" :value="v.id">
                {{ v.name }}
              </option>
            </select></label
          ><label
            >Участок<select v-model="form.plot_id" required>
              <option v-for="p in state.plots" :key="p.id" :value="p.id">
                {{ p.name || p.code }}
              </option>
            </select></label
          ><label
            >Год посадки<input
              type="number"
              min="1800"
              :max="currentYear"
              v-model.number="form.planted_year"
              placeholder="Необязательно"
          /></label>
          <div class="wide">
            <button class="owner-button" :disabled="busy">Посадить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'writeoff'"
          class="owner-form"
          @submit.prevent="
            action(
              '/admin/write-offs',
              {
                batch_id: selected?.id ?? null,
                variety_id: selected?.variety_id,
                stage: selected?.stage,
                quantity: Number(form.quantity),
                confirmed: form.confirmed,
                reason: form.reason,
                write_off_date: form.write_off_date,
              },
              'POST',
              close,
            )
          "
        >
          <label v-if="error.includes('затронуты')" class="wide"
            ><span
              ><input type="checkbox" v-model="form.confirmed" /> Подтверждаю
              изменение занятого остатка</span
            ></label
          ><label
            >Дата<DateInput v-model="form.write_off_date" required /></label
          ><label
            >Количество стеблей<input
              v-model.number="form.quantity"
              type="number"
              min="1"
              required /></label
          ><label class="wide"
            >Причина<input v-model="form.reason" required
          /></label>
          <div class="wide">
            <button class="owner-button" :disabled="busy">Списать</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'movement'"
          class="owner-form"
          @submit.prevent="
            action(
              '/admin/movements',
              {
                material_id: Number(form.material_id),
                operation_kind: form.operation_kind,
                quantity: Number(form.quantity),
                purchase_price:
                  form.purchase_price === '' ? null : form.purchase_price,
                moved_on: form.moved_on,
                comment: form.comment,
              },
              'POST',
              close,
            )
          "
        >
          <label
            >Материал<select v-model="form.material_id" required>
              <option v-for="m in state.materials" :key="m.id" :value="m.id">
                {{ m.name }}
              </option>
            </select></label
          ><label
            >Операция<select v-model="form.operation_kind">
              <option value="IN">Поступление</option>
              <option value="OUT">Расход</option>
            </select></label
          ><label
            >Количество<input
              v-model.number="form.quantity"
              type="number"
              min="0.01"
              step="0.01"
              required /></label
          ><label v-if="form.operation_kind === 'IN'"
            >Закупочная цена, ₽<input
              type="number"
              step="0.01"
              min="0"
              v-model.number="form.purchase_price"
              placeholder="Необязательно" /></label
          ><label>Дата<DateInput v-model="form.moved_on" required /></label
          ><label class="wide"
            >Комментарий<input v-model="form.comment"
          /></label>
          <div class="wide">
            <button class="owner-button" :disabled="busy">Сохранить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'manual'"
          class="owner-form"
          @submit.prevent="saveManual"
        >
          <label
            >Имя покупателя<input
              v-model="form.recipient_name"
              required /></label
          ><label
            >Телефон<input
              v-model="form.recipient_phone"
              type="tel"
              required /></label
          ><label
            >Дата получения<DateInput
              v-model="form.desired_date"
              required /></label
          ><label
            >Получение<select v-model="form.fulfillment">
              <option value="PICKUP">Самовывоз</option>
              <option value="TAXI">Такси</option>
            </select></label
          ><label
            >Канал<select v-model="form.channel">
              <option value="PHONE">Телефон</option>
              <option value="MESSENGER">Мессенджер</option>
            </select></label
          ><label class="wide"
            >Состав букета
            <select v-model="form.template_id">
              <option :value="undefined">Подобрать состав</option>
              <option
                v-for="t in state.templates.filter((r: Row) => r.published)"
                :key="t.id"
                :value="t.id"
              >
                {{ t.name }} · {{ money(t.price) }}
              </option>
            </select>
          </label>
          <BouquetComposition
            v-if="!form.template_id"
            :form="form"
            :varieties="state.varieties.filter((v: Row) => v.active)"
            :materials="state.materials.filter((m: Row) => m.active)"
          />
          <label class="wide"
            >Комментарий и адрес для такси<textarea
              v-model="form.comment"
            ></textarea></label
          ><label
            ><span
              ><input v-model="form.is_preorder" type="checkbox" />
              Предзаказ</span
            ></label
          >
          <div class="wide">
            <button class="owner-button" :disabled="busy">Создать заказ</button>
          </div>
        </form>
        <div v-else-if="modal === 'order' && selected">
          <p>
            <strong>Заказ № {{ selected.id }}</strong> ·
            {{ date(selected.desired_date) }} ·
            {{ label(selected.fulfillment) }}
          </p>
          <p>
            {{
              isMock
                ? "Имя покупателя · Телефон"
                : (selected.customer_name || selected.recipient_name) +
                  " · " +
                  (selected.customer_phone || selected.recipient_phone)
            }}
          </p>
          <div class="owner-table-wrap">
            <table class="owner-table">
              <thead>
                <tr>
                  <th>Состав</th>
                  <th>Количество</th>
                  <th>Цена</th>
                </tr>
              </thead>
              <tbody>
                <template v-for="item in selected.items || []" :key="item.id"
                  ><tr v-for="f in item.flowers || []" :key="'f' + f.id">
                    <td>
                      {{ f.name || vname(f.variety_id) }} · {{ label(f.stage) }}
                    </td>
                    <td>{{ f.quantity }}</td>
                    <td>{{ money(f.unit_price_snapshot) }}</td>
                  </tr>
                  <tr v-for="m in item.materials || []" :key="'m' + m.id">
                    <td>{{ m.name || mname(m.material_id) }}</td>
                    <td>{{ m.quantity }}</td>
                    <td>{{ money(m.unit_price_snapshot) }}</td>
                  </tr></template
                >
              </tbody>
            </table>
          </div>
          <p>
            Скидка {{ selected.discount_percent }} % ·
            {{ money(selected.discount_amount) }}<br /><strong
              >Итого {{ money(selected.total) }}</strong
            >
          </p>
          <p v-if="selected.comment && !isMock">
            Комментарий: {{ selected.comment }}
          </p>
          <div class="owner-form">
            <p class="wide">
              {{ label(selected.status) }} ·
              {{
                selected.is_paid
                  ? "Оплачен полностью"
                  : `Получено ${money(selected.paid_amount || 0)} из ${money(selected.total)}`
              }}
            </p>
            <p v-if="selected.missing?.length" class="wide error">
              До сборки требуется срезка. Не хватает:
              {{ selected.missing.join(", ") }}
            </p>
            <template v-if="next[selected.status]"
              ><label v-if="selected.status === 'CREATED'"
                >Дата получения<DateInput
                  v-model="form.desired_date"
                  required /></label
              ><label v-if="['CREATED', 'CONFIRMED'].includes(selected.status)"
                ><span
                  >Получено, ₽ (итого
                  {{ money(selected.total) }})<input
                    type="number"
                    min="0"
                    step="0.01"
                    :max="Number(selected.total)"
                    v-model.number="form.paid_amount" /></span
              ></label><template v-if="selected.status === 'CONFIRMED'"
                ><label v-for="(_, id) in form.actual" :key="id"
                  >Расход · {{ mname(id)
                  }}<input
                    type="number"
                    step="0.001"
                    min="0"
                    v-model.number="form.actual[id]" /></label
              ></template>
              <div class="wide owner-actions">
                <button
                  class="owner-button"
                  :disabled="busy"
                  @click="advance(next[selected.status])"
                >
                  {{ verb[selected.status] }}</button
                ><button
                  v-if="['CREATED', 'CONFIRMED'].includes(selected.status)"
                  class="owner-link"
                  :disabled="busy"
                  @click="advance(selected.status)"
                >
                  Сохранить изменения</button
                ><button
                  class="owner-link"
                  :disabled="busy"
                  @click="advance('CANCELLED')"
                >
                  Отменить заказ
                </button>
              </div></template
            >
            <div class="wide">
              <PhotoUpload
                label="Загрузить фото букета"
                @change="orderPhoto"
              /><img
                v-if="selected.photo_url"
                :src="selected.photo_url"
                style="width: 130px"
                alt="Готовый букет"
              />
            </div>
          </div>
        </div>
        <div v-else-if="modal === 'client' && selected">
          <div class="owner-card-head">
            <h3>{{ selected.name }}</h3>
            <button class="owner-link" @click="open('customer', selected)">
              Изменить клиента
            </button>
          </div>
          <p>{{ selected.phone }} · Скидка {{ Number(selected.discount) }} %</p>
          <p>
            Покупок: {{ selected.paid_orders }} · Сумма:
            {{ money(selected.total) }}
          </p>
          <p
            v-for="r in orders.filter((o) => o.customer_id === selected?.id)"
            :key="r.id"
          >
            № {{ r.id }} · {{ date(r.desired_date) }} · {{ label(r.status) }} ·
            {{ money(r.total) }}
          </p>
        </div>
        <form
          v-else-if="modal === 'customer'"
          class="owner-form"
          @submit.prevent="saveCustomer"
        >
          <label class="wide"
            >Имя<input v-model="form.name" required /></label
          ><label class="wide"
            >Телефон<input
              v-model="form.phone"
              type="tel"
              placeholder="+7"
              required
          /></label>
          <div class="wide">
            <button class="owner-button" :disabled="busy">Сохранить</button>
          </div>
        </form>
        <form
          v-else-if="modal === 'plot'"
          class="owner-form"
          @submit.prevent="action('/admin/plots', form, 'POST', close)"
        >
          <label class="wide"
            >Название участка<input v-model="form.name" required /></label
          >
          <div class="wide">
            <p class="owner-muted">
              Нажмите на карту, чтобы отметить углы участка. Контур замыкается
              автоматически; нужно не меньше трёх точек.
            </p>
            <div class="map-scroll owner-plot-scroll">
              <div class="owner-map owner-plot-map" @click="plotClick">
                <img
                  class="owner-map-image"
                  src="/assets/garden-map.webp"
                  alt="План сада"
                  draggable="false"
                />
                <svg
                  class="owner-map-overlay"
                  viewBox="0 0 1 1"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <polygon
                    v-for="p in state.plots.filter(
                      (x: Row) => plotPolygon(x.points).length >= 3,
                    )"
                    :key="`existing-${p.id}`"
                    :points="svgPoints(plotPolygon(p.points))"
                    :stroke="plotColor(p)"
                    :fill="plotColor(p)"
                  />
                  <polygon
                    v-if="plotPolygon(form.points).length >= 3"
                    :points="svgPoints(plotPolygon(form.points))"
                    :stroke="form.color"
                    :fill="form.color"
                  />
                  <polyline
                    v-else-if="plotPolygon(form.points).length"
                    :points="svgPoints(plotPolygon(form.points))"
                    :stroke="form.color"
                  />
                </svg>
                <span
                  v-for="(point, i) in plotPolygon(form.points)"
                  :key="i"
                  class="owner-plot-point"
                  :style="{
                    left: `${point[0] * 100}%`,
                    top: `${point[1] * 100}%`,
                  }"
                ></span>
              </div>
            </div>
            <div class="owner-plot-tools">
              <span class="owner-muted"
                >Точек: {{ plotPolygon(form.points).length }} · минимум
                три</span
              >
              <button
                type="button"
                class="owner-link"
                :disabled="!plotPolygon(form.points).length"
                @click="undoPlotPoint"
              >
                Убрать точку</button
              ><button
                type="button"
                class="owner-link"
                :disabled="!plotPolygon(form.points).length"
                @click="form.points = []"
              >
                Очистить
              </button>
            </div>
          </div>
          <button
            class="owner-button"
            :disabled="busy || plotPolygon(form.points).length < 3"
          >
            Сохранить
          </button>
          <div class="wide owner-plot-list">
            <h3>Добавленные участки</h3>
            <p v-if="!state.plots.length" class="owner-muted">
              Пока нет ни одного участка.
            </p>
            <div
              v-for="p in state.plots"
              :key="`row-${p.id}`"
              class="owner-plot-row"
            >
              <span
                class="owner-plot-swatch"
                :style="{ background: plotColor(p) }"
              ></span>
              <span class="owner-plot-name"
                >{{ p.name }}
                <span class="owner-muted">{{ p.code }}</span></span
              >
              <span class="owner-muted"
                >Кустов: {{ plotBushCount(p.id) }}</span
              >
              <button
                type="button"
                class="owner-link owner-danger"
                :disabled="busy"
                @click="deletePlot(p)"
              >
                Удалить
              </button>
            </div>
          </div>
        </form>
        <form
          v-else-if="modal === 'batch' && selected"
          class="owner-form"
          @submit.prevent="
            action(
              `/admin/batches/${selected.id}/edit`,
              {
                expires_on: form.expires_on || null,
                priority: !!form.priority,
              },
              'PATCH',
              close,
            )
          "
        >
          <label class="wide"
            >Срок хранения (пригодна до)<DateInput
              v-model="form.expires_on" /></label
          ><label class="wide"
            ><span
              ><input v-model="form.priority" type="checkbox" /> Реализовать в
              первую очередь</span
            ></label
          >
          <div class="wide">
            <button class="owner-button" :disabled="busy">
              Сохранить партию
            </button>
          </div>
        </form>
        <form
          v-else-if="modal === 'opening'"
          class="owner-form"
          @submit.prevent="
            action(
              '/admin/opening',
              {
                batch_id: selected?.id ?? null,
                variety_id: selected?.variety_id,
                quantity: form.quantity,
                confirmed: !!form.confirmed,
              },
              'POST',
              close,
            )
          "
        >
          <label class="wide"
            >Сколько бутонов раскрылось<input
              v-model.number="form.quantity"
              type="number"
              min="1"
              required /></label
          ><label v-if="error.includes('затронуты')" class="wide"
            ><span
              ><input type="checkbox" v-model="form.confirmed" /> Подтверждаю
              изменение занятого остатка</span
            ></label
          ><button class="owner-button">Изменить стадию</button>
        </form>
        <form
          v-else-if="modal === 'cuts'"
          class="owner-form"
          @submit.prevent="action('/admin/cuts', form, 'POST', close)"
        >
          <label
            >Дата срезки<DateInput v-model="form.cut_date" required
          /></label>
          <div class="wide cutline" v-for="(r, i) in form.rows" :key="i">
            <label
              >Сорт<select v-model="r.variety_id" @change="r.bush_id = null">
                <option
                  v-for="v in state.varieties.filter((x: Row) => x.active)"
                  :value="v.id"
                  :key="v.id"
                >
                  {{ v.name }}
                </option>
              </select></label
            ><label
              >Куст<select v-model="r.bush_id">
                <option :value="null">Без указания</option>
                <option
                  v-for="b in state.bushes.filter(
                    (x: Row) => x.variety_id === r.variety_id && x.is_active,
                  )"
                  :value="b.id"
                  :key="b.id"
                >
                  {{ b.code }}
                </option>
              </select></label
            ><label
              >Бутоны<input
                type="number"
                min="0"
                v-model.number="r.buds"
                required /></label
            ><label
              >Раскрытые<input
                type="number"
                min="0"
                v-model.number="r.opened"
                required /></label
            ><button
              v-if="form.rows.length > 1"
              type="button"
              class="owner-link"
              @click="form.rows.splice(i, 1)"
            >
              Убрать
            </button>
          </div>
          <button
            type="button"
            class="owner-link"
            @click="form.rows.push(cutLine())"
          >
            + Добавить сорт</button
          ><button class="owner-button" :disabled="busy">
            Сохранить срезку
          </button>
        </form>
      </div>
    </div>
  </div>
</template>
