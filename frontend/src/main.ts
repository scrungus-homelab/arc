import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import '@fontsource/ibm-plex-mono/latin-600.css'
import '@fontsource/inter/latin-400.css'
import './dashboard.css'
import { mount } from 'svelte'
import App from './App.svelte'
import { initializeSession } from './session'
initializeSession().then((ready) => {
  if (ready) mount(App, { target: document.getElementById('overview')! })
})
