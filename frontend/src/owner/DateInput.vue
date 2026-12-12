<script setup lang="ts">
import { computed } from "vue";
const props = defineProps<{ modelValue?: string | null; required?: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: string] }>();
const value = computed(() =>
  /^\d{4}-\d{2}-\d{2}$/.test(props.modelValue || "")
    ? props.modelValue!.split("-").reverse().join(".")
    : props.modelValue || "",
);
function input(event: Event) {
  const target = event.target as HTMLInputElement;
  const digits = target.value.replace(/\D/g, "").slice(0, 8);
  const formatted = [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4, 8)]
    .filter(Boolean)
    .join(".");
  target.value = formatted;
  if (digits.length === 8) {
    const day = Number(digits.slice(0, 2)),
      month = Number(digits.slice(2, 4)),
      year = Number(digits.slice(4, 8));
    const date = new Date(Date.UTC(year, month - 1, day));
    if (
      date.getUTCFullYear() === year &&
      date.getUTCMonth() === month - 1 &&
      date.getUTCDate() === day
    ) {
      target.setCustomValidity("");
      emit(
        "update:modelValue",
        `${digits.slice(4, 8)}-${digits.slice(2, 4)}-${digits.slice(0, 2)}`,
      );
      return;
    }
  }
  target.setCustomValidity(
    digits.length
      ? "Введите корректную дату в формате ДД.ММ.ГГГГ"
      : props.required
        ? "Укажите дату"
        : "",
  );
  emit("update:modelValue", formatted);
}
</script>
<template>
  <input
    :value="value"
    inputmode="numeric"
    placeholder="ДД.ММ.ГГГГ"
    maxlength="10"
    :required="required"
    @input="input"
  />
</template>
