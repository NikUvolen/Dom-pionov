<script setup lang="ts">
import { ref } from "vue";
defineProps<{ label?: string }>();
const emit = defineEmits<{ change: [file: File] }>();
const input = ref<HTMLInputElement | null>(null),
  name = ref("");
function changed(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (file) {
    name.value = file.name;
    emit("change", file);
  }
}
</script>
<template>
  <div class="owner-upload">
    <input
      ref="input"
      class="visually-hidden"
      type="file"
      accept="image/*"
      tabindex="-1"
      @change="changed"
    /><button
      type="button"
      class="owner-button owner-secondary"
      @click="input?.click()"
    >
      {{ label || "Загрузить фото" }}</button
    ><span v-if="name">{{ name }}</span>
  </div>
</template>
