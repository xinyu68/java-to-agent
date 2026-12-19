import DefaultTheme from 'vitepress/theme'
import Layout from './Layout.vue'
import Handbook from './Handbook.vue'
import HybridLab from './HybridLab.vue'
import CodingLab from './CodingLab.vue'
import ReconcileLab from './ReconcileLab.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('Handbook', Handbook)
    app.component('HybridLab', HybridLab)
    app.component('CodingLab', CodingLab)
    app.component('ReconcileLab', ReconcileLab)
  },
}
