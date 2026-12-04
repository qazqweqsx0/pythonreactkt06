// Карточка задачи в колонке доски.
// Исполнителей может быть несколько — показываем их списком.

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
      </div>
    </article>
  )
}
