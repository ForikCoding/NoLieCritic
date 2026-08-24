<template>
  <div class="word-cloud" ref="container"></div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import cloud from 'd3-cloud'

const props = defineProps({
  // [{ word, rate }] rate 为提及率 0~1
  words: { type: Array, default: () => [] },
})

const container = ref(null)

function draw() {
  const el = container.value
  if (!el) return
  el.innerHTML = ''
  if (!props.words.length) {
    el.innerHTML = '<span class="empty-cloud">暂无热词</span>'
    return
  }

  const width = el.clientWidth || 600
  const height = 280

  // 词云数据：字号随提及率（14 ~ 52px），颜色色深随热度
  const data = props.words.map((d) => ({
    text: d.word,
    size: 14 + Number(d.rate) * 38,
    rate: Number(d.rate) || 0,
  }))

  // 多色调色板（提前到 draw 顶部，避免 const TDZ 在异步回调中报错）
  const colors = [
    'hsl(220, 70%, 45%)',  // 蓝
    'hsl(280, 65%, 50%)',  // 紫
    'hsl(330, 70%, 50%)',  // 粉红
    'hsl(20, 80%, 50%)',   // 橙
    'hsl(160, 60%, 42%)',  // 绿
    'hsl(195, 75%, 45%)',  // 青
    'hsl(0, 70%, 48%)',    // 红
    'hsl(45, 80%, 48%)',   // 黄棕
  ]

  function wordColor(text) {
    let h = 0
    for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) | 0
    return colors[Math.abs(h) % colors.length]
  }

  // 多角度旋转：大部分水平，部分倾斜，少数竖排，模仿经典 Wordle 风格
  const layout = cloud()
    .size([width, height])
    .words(data)
    .padding(1)
    .rotate(() => {
      const r = Math.random()
      if (r < 0.55) return 0           // 大部分水平
      if (r < 0.75) return 30          // 轻微倾斜
      if (r < 0.9) return -30
      return 90                        // 少数完全竖排
    })
    .fontSize((d) => d.size)
    .fontWeight((d) => (d.size > 30 ? 'bold' : 'normal'))
    .on('end', render)
    .start()

  function render(words) {
    const SVG_NS = 'http://www.w3.org/2000/svg'
    const svg = document.createElementNS(SVG_NS, 'svg')
    svg.setAttribute('width', width)
    svg.setAttribute('height', height)

    const g = document.createElementNS(SVG_NS, 'g')
    g.setAttribute('transform', `translate(${width / 2},${height / 2})`)

    words.forEach((d) => {
      const text = document.createElementNS(SVG_NS, 'text')
      text.setAttribute('font-size', d.size)
      // 大词加粗，小词正常；颜色色深随热度
      text.setAttribute('font-weight', d.size > 30 ? 'bold' : 'normal')
      text.setAttribute('fill', wordColor(d.text))
      text.setAttribute('font-family', '-apple-system, "PingFang SC", "Microsoft YaHei", sans-serif')
      text.setAttribute('text-anchor', 'middle')
      text.setAttribute('transform', `translate(${d.x},${d.y})rotate(${d.rotate})`)
      text.textContent = d.text
      text.setAttribute('title', `${d.text}：提及率 ${(d.rate * 100).toFixed(1)}%`)
      g.appendChild(text)
    })

    svg.appendChild(g)
    el.appendChild(svg)
  }
}

onMounted(draw)
watch(() => props.words, draw, { deep: true })
</script>

<style scoped>
.word-cloud {
  width: 100%;
  min-height: 260px;
  background: var(--bg);
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-cloud {
  color: var(--text-secondary);
  font-size: 14px;
}
</style>
