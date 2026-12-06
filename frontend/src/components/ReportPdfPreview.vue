<script setup lang="ts">
import {nextTick, onUnmounted, ref, watch} from 'vue';
import {getDocument, GlobalWorkerOptions} from 'pdfjs-dist';
import type {PDFDocumentLoadingTask, PDFDocumentProxy, RenderTask} from 'pdfjs-dist';
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

GlobalWorkerOptions.workerSrc = workerUrl;
const props = defineProps<{id: string}>();
const container = ref<HTMLDivElement | null>(null);
const loading = ref(false), rendering = ref(false), error = ref('');
const pageNumber = ref(1), pageCount = ref(0);
let generation = 0, pageGeneration = 0;
let controller: AbortController | null = null;
let loadingTask: PDFDocumentLoadingTask | null = null;
let documentProxy: PDFDocumentProxy | null = null;
let renderTask: RenderTask | null = null;

function clearCanvas() {
  const root = container.value;
  if (!root) return;
  for (const canvas of root.querySelectorAll('canvas')) {
    canvas.width = 0;
    canvas.height = 0;
  }
  root.replaceChildren();
}

async function release() {
  pageGeneration++;
  controller?.abort();
  controller = null;
  renderTask?.cancel();
  renderTask = null;
  const task = loadingTask;
  loadingTask = null;
  documentProxy = null;
  if (task) await task.destroy().catch(() => {});
  clearCanvas();
}

async function renderPage() {
  const pdf = documentProxy;
  if (!pdf) return;
  const current = ++pageGeneration;
  rendering.value = true;
  error.value = '';
  renderTask?.cancel();
  renderTask = null;
  const index = pageNumber.value;
  let canvas: HTMLCanvasElement | null = null;
  try {
    const page = await pdf.getPage(index);
    if (current !== pageGeneration) return;
    const viewport = page.getViewport({scale: 1.5});
    canvas = document.createElement('canvas');
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    canvas.setAttribute('aria-label', `Страница ${index}`);
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Не удалось показать страницу отчёта.');
    const task = page.render({canvasContext: context, viewport});
    renderTask = task;
    await task.promise;
    if (current !== pageGeneration) return;
    clearCanvas();
    container.value?.append(canvas);
    canvas = null;
  } catch (e) {
    if (current === pageGeneration) error.value = e instanceof Error ? e.message : 'Не удалось показать страницу отчёта.';
  } finally {
    if (canvas) { canvas.width = 0; canvas.height = 0; }
    if (current === pageGeneration) { rendering.value = false; renderTask = null; }
  }
}

async function load() {
  const current = ++generation;
  await release();
  if (current !== generation) return;
  pageCount.value = 0;
  pageNumber.value = 1;
  loading.value = true;
  error.value = '';
  controller = new AbortController();
  try {
    const response = await fetch(`/api/v1/admin/report-runs/${encodeURIComponent(props.id)}/pdf?inline=true`, {
      credentials: 'include',
      signal: controller.signal,
    });
    if (!response.ok) throw new Error('Не удалось загрузить отчёт. Попробуйте сформировать его снова.');
    const bytes = await response.arrayBuffer();
    if (current !== generation) return;
    const task = getDocument({data: bytes, isEvalSupported: false});
    loadingTask = task;
    const pdf = await task.promise;
    if (current !== generation) { await task.destroy(); return; }
    documentProxy = pdf;
    pageCount.value = pdf.numPages;
    await nextTick();
    await renderPage();
  } catch (e) {
    if (current === generation) {
      await release();
      error.value = e instanceof Error ? e.message : 'Не удалось показать отчёт.';
    }
  } finally {
    if (current === generation) loading.value = false;
  }
}

function changePage(delta: number) {
  const next = pageNumber.value + delta;
  if (next < 1 || next > pageCount.value) return;
  pageNumber.value = next;
  void renderPage();
}
watch(() => props.id, load, {immediate: true});
onUnmounted(() => { generation++; void release(); });
</script>

<template>
  <section class="pdf-preview" aria-label="Предварительный просмотр отчёта">
    <p v-if="loading" role="status">Загружаем отчёт…</p>
    <p v-if="error" class="error" role="alert">{{error}}</p>
    <div v-if="pageCount" class="page-navigation">
      <button type="button" class="button secondary" :disabled="loading || rendering || pageNumber <= 1" @click="changePage(-1)">Назад</button>
      <span aria-live="polite">Страница {{pageNumber}} из {{pageCount}}</span>
      <button type="button" class="button secondary" :disabled="loading || rendering || pageNumber >= pageCount" @click="changePage(1)">Вперёд</button>
    </div>
    <div ref="container" class="pdf-pages" :aria-busy="loading || rendering"></div>
    <p class="full-size"><a :href="`/api/v1/admin/report-runs/${encodeURIComponent(id)}/pdf?inline=true`" target="_blank" rel="noopener">Открыть отчёт в полном размере</a></p>
  </section>
</template>

<style scoped>
.pdf-preview { min-width: 0; margin-top: 1.25rem; padding: 1rem; background: #e9e5df; border-radius: 12px; }
.page-navigation { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .75rem; margin-bottom: 1rem; }
.pdf-pages { display: grid; min-width: 0; justify-items: center; }
.pdf-pages :deep(canvas) { display: block; max-width: 100%; width: min(100%, 794px); height: auto; background: #fff; box-shadow: 0 2px 9px #493b3620; }
.full-size { margin: 1rem 0 0; text-align: center; }
@media (max-width: 600px) { .pdf-preview { padding: .5rem; } }
</style>
