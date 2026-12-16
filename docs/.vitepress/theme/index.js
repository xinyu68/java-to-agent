import DefaultTheme from 'vitepress/theme'
import Layout from './Layout.vue'
import Handbook from './Handbook.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('Handbook', Handbook)
  },
}
