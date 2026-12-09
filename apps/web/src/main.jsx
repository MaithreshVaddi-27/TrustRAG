import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import ErrorBoundary from './components/shared/ErrorBoundary.jsx'
import SessionQueryProvider from './components/shared/SessionQueryProvider.jsx'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <SessionQueryProvider>
          <App />
        </SessionQueryProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
)
