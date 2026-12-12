<script setup lang="ts">
type Row = Record<string, any>;
defineProps<{ form: Row; varieties: Row[]; materials: Row[] }>();
</script>
<template>
  <div class="wide">
    <h3>Цветы</h3>
    <div v-for="(item, i) in form.flowers" :key="i" class="owner-actions">
      <select aria-label="Сорт" v-model="item.variety_id" required>
        <option v-for="v in varieties" :key="v.id" :value="v.id">
          {{ v.name }}
        </option></select
      ><select aria-label="Стадия" v-model="item.stage">
        <option value="BUD">Бутон</option>
        <option value="OPEN">Раскрытый</option></select
      ><input
        v-model.number="item.quantity"
        aria-label="Количество стеблей"
        type="number"
        min="1"
        required
        style="width: 85px"
      /><button
        type="button"
        class="owner-link"
        @click="form.flowers.splice(i, 1)"
      >
        Удалить
      </button>
    </div>
    <button
      type="button"
      class="owner-link"
      @click="
        form.flowers.push({
          variety_id: varieties[0]?.id,
          stage: 'BUD',
          quantity: 1,
        })
      "
    >
      + Добавить сорт
    </button>
  </div>
  <div class="wide">
    <h3>Материалы</h3>
    <div v-for="(item, i) in form.materials" :key="i" class="owner-actions">
      <select
        aria-label="Материал"
        v-model="item.material_id"
        @change="
          item.quantity = Number(
            materials.find((m) => m.id === item.material_id)?.per_bouquet || 1,
          )
        "
        required
      >
        <option v-for="m in materials" :key="m.id" :value="m.id">
          {{ m.name }}
        </option></select
      ><input
        v-model.number="item.quantity"
        aria-label="Количество материала"
        type="number"
        min="0.001"
        step="0.001"
        required
        style="width: 100px"
      /><button
        type="button"
        class="owner-link"
        @click="form.materials.splice(i, 1)"
      >
        Удалить
      </button>
    </div>
    <button
      type="button"
      class="owner-link"
      @click="
        form.materials.push({
          material_id: materials[0]?.id,
          quantity: Number(materials[0]?.per_bouquet || 1),
        })
      "
    >
      + Добавить материал
    </button>
  </div>
</template>
