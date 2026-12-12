<script setup lang="ts">
defineProps<{ name: string }>();
</script>
<template>
  <svg class="owner-nav-icon" viewBox="0 0 24 24" aria-hidden="true">
    <template v-if="name === 'dashboard'">
      <path d="M3 10l9-7 9 7v10H4V10m5 10v-7h6v7" />
    </template>
    <template v-else-if="name === 'garden'">
      <path
        d="M12 22v-9m0 4C5 17 3 12 4 9c5 0 8 3 8 8m0-4c0-6 4-9 9-9 0 5-3 9-9 9"
      />
    </template>
    <template v-else-if="name === 'orders'">
      <rect x="5" y="7" width="14" height="14" rx="2" />
      <path d="M9 8V5a3 3 0 016 0v3" />
    </template>
    <template v-else-if="name === 'assortment'">
      <circle cx="12" cy="9" r="3" />
      <path
        d="M12 6C5-2 2 7 9 9c-9 3-3 10 3 3 5 7 12 0 3-3 7-2 4-11-3-3M12 12v10m0-3l-5-3m5 3l5-3"
      />
    </template>
    <template v-else-if="name === 'customers'">
      <circle cx="9" cy="8" r="3" />
      <path
        d="M2 21v-3a7 7 0 0114 0v3m2-18a3 3 0 010 6m1 4a5 5 0 013 5v3"
      />
    </template>
    <template v-else-if="name === 'reports'">
      <path d="M3 21h18M6 17v-6m6 6V3m6 14V8" />
    </template>
  </svg>
</template>
