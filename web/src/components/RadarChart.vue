<template>
  <div class="radar-chart">
    <svg :viewBox="`0 0 ${size} ${size}`" class="radar-svg">
      <!-- 网格（4 层） -->
      <polygon
        v-for="level in levels"
        :key="'grid-' + level"
        :points="gridPoints(level)"
        class="radar-grid"
      />
      <!-- 轴线 -->
      <line
        v-for="(d, i) in props.dimensions"
        :key="'axis-' + i"
        :x1="cx" :y1="cy"
        :x2="point(d.score, i).x" :y2="point(d.score, i).y"
        class="radar-axis"
      />
      <!-- 数据多边形 -->
      <polygon
        :points="dataPoints"
        class="radar-data"
      />
      <!-- 数据点 -->
      <circle
        v-for="(d, i) in props.dimensions"
        :key="'dot-' + i"
        :cx="point(d.score, i).x" :cy="point(d.score, i).y"
        r="3" class="radar-dot"
      />
      <!-- 标签 -->
      <text
        v-for="(d, i) in props.dimensions"
        :key="'label-' + i"
        :x="labelPos(i).x" :y="labelPos(i).y"
        class="radar-label"
      >{{ d.label }}</text>
    </svg>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  // [{ key, label, score }] score 0~100
  dimensions: { type: Array, default: () => [] },
})

const size = 260
const cx = size / 2
const cy = size / 2
const radius = size / 2 - 34
const levels = [0.25, 0.5, 0.75, 1]

function point(score, index) {
  const angle = (Math.PI * 2 * index) / props.dimensions.length - Math.PI / 2
  const r = (Number(score) || 0) / 100 * radius
  return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) }
}

function gridPoints(level) {
  return props.dimensions
    .map((_, i) => {
      const angle = (Math.PI * 2 * i) / props.dimensions.length - Math.PI / 2
      const r = radius * level
      return `${cx + r * Math.cos(angle)},${cy + r * Math.sin(angle)}`
    })
    .join(' ')
}

const dataPoints = computed(() =>
  props.dimensions
    .map((d, i) => {
      const p = point(d.score, i)
      return `${p.x},${p.y}`
    })
    .join(' ')
)

function labelPos(index) {
  const angle = (Math.PI * 2 * index) / props.dimensions.length - Math.PI / 2
  const r = radius + 22
  return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) }
}
</script>

<style scoped>
.radar-chart {
  display: flex;
  justify-content: center;
}

.radar-svg {
  width: 100%;
  max-width: 280px;
}

.radar-grid {
  fill: none;
  stroke: #e5e5e5;
  stroke-width: 1;
}

.radar-axis {
  stroke: #e5e5e5;
  stroke-width: 1;
}

.radar-data {
  fill: rgba(255, 90, 60, 0.25);
  stroke: #ff5a3c;
  stroke-width: 2;
}

.radar-dot {
  fill: #ff5a3c;
}

.radar-label {
  font-size: 11px;
  fill: var(--text-secondary, #888);
  text-anchor: middle;
  dominant-baseline: middle;
}
</style>
