// Два маленьких компонента для состояний загрузки и ошибки,
// чтобы не повторять одинаковую разметку на каждой странице.

import styles from './Status.module.css'

export function Loader({ text = 'Загрузка…' }: { text?: string }) {
  return (
    <div className={styles.loader}>
      <span className={styles.spinner} />
      <span>{text}</span>
    </div>
  )
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className={styles.errorBox}>
      <p className={styles.errorText}>{message}</p>
      {onRetry && (
        <button className={styles.retryButton} onClick={onRetry} type="button">
          Повторить
        </button>
      )}
    </div>
  )
}
