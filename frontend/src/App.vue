<template>
  <NConfigProvider :locale="zhCN" :date-locale="dateZhCN" :theme-overrides="themeOverrides">
    <NMessageProvider>
      <NDialogProvider>
        <NNotificationProvider>
          <router-view />
        </NNotificationProvider>
      </NDialogProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>

<script setup>
import {
  NConfigProvider,
  NMessageProvider,
  NDialogProvider,
  NNotificationProvider,
  zhCN,
  dateZhCN,
} from 'naive-ui'

const themeOverrides = {
  common: {
    primaryColor: '#a67c52',
    primaryColorHover: '#8d6e4c',
    primaryColorPressed: '#735a3a',
    bodyColor: '#f5f1e6',
    cardColor: '#fffcf5',
    modalColor: '#fffcf5',
    popoverColor: '#fffcf5',
    tableColor: '#fffcf5',
    inputColor: '#fffcf5',
    borderColor: '#dbd0ba',
    borderRadius: '4px',
    textColorBase: '#4a3f35',
    textColor1: '#4a3f35',
    textColor2: '#7d6b56',
    textColor3: '#7d6b56',
    placeholderColor: '#a09078',
    hoverColor: '#ece5d8',
    closeIconColor: '#7d6b56',
    closeIconColorHover: '#4a3f35',
    closeIconColorPressed: '#4a3f35',
    scrollbarColor: '#dbd0ba',
    scrollbarColorHover: '#c9bc9f',
    scrollbarWidth: '8px',
    scrollbarHeight: '8px',
    fontFamily: '"Lora", "Noto Serif SC", Georgia, serif',
    fontFamilyMono: '"IBM Plex Mono", ui-monospace, monospace',
  },
  Button: {
    colorPrimary: '#a67c52',
    colorHoverPrimary: '#8d6e4c',
    colorPressedPrimary: '#735a3a',
    borderRadiusSmall: '4px',
    borderRadiusMedium: '4px',
    borderRadiusLarge: '4px',
  },
  Menu: {
    itemColorHover: 'rgba(166, 124, 82, 0.12)',
    itemColorActive: 'rgba(166, 124, 82, 0.18)',
    itemTextColorActive: '#4a3f35',
    itemTextColorActiveHover: '#4a3f35',
  },
  Card: {
    color: '#fffcf5',
    colorModal: '#fffcf5',
    borderColor: '#dbd0ba',
    borderRadius: '8px',
  },
  Input: {
    borderHover: '#a67c52',
    borderFocus: '#a67c52',
  },
}
</script>
