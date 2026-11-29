<script setup lang="ts">
import { useData } from 'vitepress'

const { isDark } = useData()
</script>

<template>
  <div class="al-phone-stage" aria-hidden="true">
    <div class="al-phone-glow"></div>
    <div class="al-phone-frame">
      <div class="al-phone-speaker"></div>
      <img
        :src="isDark ? '/showcase/hero-phone-dark.png' : '/showcase/hero-phone-light.png'"
        alt="AnimeLab Android app interface preview"
        class="al-phone-screen"
      />
    </div>
  </div>
</template>

<style scoped>
.al-phone-stage {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  max-width: 245px;
  margin: 0 auto;
}

.al-phone-glow {
  position: absolute;
  inset: -18%;
  border-radius: 50%;
  background: radial-gradient(
    circle,
    rgba(103, 204, 216, 0.24) 0%,
    rgba(74, 182, 196, 0.1) 48%,
    transparent 72%
  );
  filter: blur(36px);
  pointer-events: none;
}

.al-phone-frame {
  position: relative;
  width: 224px;
  padding: 8px;
  border-radius: 30px;
  background: #101215;
  border: 2px solid rgba(255, 255, 255, 0.12);
  box-shadow: 0 24px 52px rgba(0, 0, 0, 0.45);
  transition: transform 0.25s ease;
}

.al-phone-frame:hover {
  transform: translateY(-3px);
}

.al-phone-speaker {
  position: absolute;
  top: 13px;
  left: 50%;
  transform: translateX(-50%);
  width: 44px;
  height: 4px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  z-index: 2;
}

.al-phone-screen {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 22px;
  object-fit: cover;
}
</style>
