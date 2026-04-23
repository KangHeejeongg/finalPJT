import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

// StrictMode 제거: MediaPipe Camera는 useEffect 이중 실행 시 충돌 발생
createRoot(document.getElementById('root')).render(<App />)
