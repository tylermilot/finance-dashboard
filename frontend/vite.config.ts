import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // Forward API calls to the FastAPI backend so the browser sees one origin.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
