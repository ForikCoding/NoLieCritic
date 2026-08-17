<template>
  <div class="app">
    <header class="app-header">
      <router-link to="/" class="logo">🍜 真探</router-link>
      <nav class="nav">
        <router-link to="/" class="nav-link" active-class="active">商家</router-link>
        <router-link to="/users" class="nav-link" active-class="active">用户</router-link>
      </nav>
      <span class="tagline">不看刷出来的高分，只看吃出来的真相</span>
    </header>
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>

<script setup>
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

:root {
  --primary: #ff5a3c;
  --primary-light: #fff1ed;
  --text: #2c2c2c;
  --text-secondary: #888;
  --border: #f0f0f0;
  --bg: #f7f7f7;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Microsoft YaHei', sans-serif;
  color: var(--text);
  background: var(--bg);
  -webkit-font-smoothing: antialiased;
}

.app {
  min-height: 100vh;
}

.app-header {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px 24px;
  background: #fff;
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 10;
}

.logo {
  font-size: 20px;
  font-weight: 700;
  color: var(--primary);
  text-decoration: none;
}

.nav {
  display: flex;
  gap: 8px;
}

.nav-link {
  font-size: 14px;
  color: var(--text-secondary);
  text-decoration: none;
  padding: 4px 10px;
  border-radius: 6px;
}

.nav-link.active {
  color: var(--primary);
  background: var(--primary-light);
  font-weight: 600;
}

.tagline {
  font-size: 13px;
  color: var(--text-secondary);
}

.app-main {
  max-width: 960px;
  margin: 0 auto;
  padding: 24px 16px;
}

.loading,
.empty {
  text-align: center;
  color: var(--text-secondary);
  padding: 60px 0;
  font-size: 14px;
}

.tag {
  display: inline-block;
  padding: 2px 10px;
  margin-right: 6px;
  border-radius: 12px;
  background: var(--primary-light);
  color: var(--primary);
  font-size: 12px;
}

.rating {
  color: #ffb400;
  font-weight: 600;
}
</style>
