// Страница 404 для любого неизвестного адреса.

import { Link } from 'react-router-dom'
import styles from './NotFoundPage.module.css'

export default function NotFoundPage() {
  return (
    <div className={styles.page}>
      <h1 className={styles.code}>404</h1>
      <p className={styles.text}>Такой страницы нет. Возможно, адрес был изменён.</p>
      <Link to="/boards" className={styles.link}>
        Перейти к доскам
      </Link>
    </div>
  )
}
