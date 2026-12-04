import type { Task } from '../types'
import styles from './TaskCard.module.css'

interface TaskCardProps {
  task: Task
  onOpen: () => void
  onDragStart: () => void
}

export default function TaskCard({ task, onOpen, onDragStart }: TaskCardProps) {
  return (
    <article
      className={styles.card}
      draggable
      onDragStart={onDragStart}
      onClick={onOpen}
      title="Нажмите, чтобы изменить. Перетащите в другую колонку."
    >
      <h4 className={styles.title}>{task.title}</h4>

      {task.description && <p className={styles.description}>{task.description}</p>}

      <div className={styles.footer}>
        {task.assignees.length > 0 ? (
          <div className={styles.assignees}>
            {task.assignees.map((user) => (
              <span key={user.id} className={styles.assignee}>
                @{user.username}
              </span>
            ))}
          </div>
        ) : (
          <span className={styles.noAssignee}>без исполнителя</span>
        )}

        {task.attachments.length > 0 && (
          <span className={styles.files} title={`Вложений: ${task.attachments.length}`}>
            <svg
              width="12"
              height="12"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <path d="M21 12.5 12.6 21a5 5 0 0 1-7-7l8.4-8.4a3.3 3.3 0 0 1 4.7 4.7l-8.4 8.4a1.7 1.7 0 0 1-2.3-2.3l7.7-7.7" />
            </svg>
            {task.attachments.length}
          </span>
        )}
      </div>
    </article>
  )
}
