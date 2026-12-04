// Модальное окно создания и редактирования задачи.
// Одна форма используется в двух режимах: создать новую или изменить существующую.

import { useState } from 'react'
import type { Task, TaskStatus, User } from '../types'
import { STATUS_TITLES, TASK_STATUSES } from '../types'
import { getErrorMessage } from '../api/client'
import styles from './TaskModal.module.css'

export interface TaskFormValues {
  title: string
  description: string
  status: TaskStatus
  assigneeId: number | null
}

interface TaskModalProps {
  heading: string
  initialValues: TaskFormValues
  users: User[]
  onSubmit: (values: TaskFormValues) => Promise<void>
  onDelete?: () => Promise<void>
  onClose: () => void
}

/** Значения формы по умолчанию для новой задачи в конкретной колонке. */
export function emptyTaskForm(status: TaskStatus): TaskFormValues {
  return { title: '', description: '', status, assigneeId: null }
}

/** Значения формы для существующей задачи. */
export function taskToForm(task: Task): TaskFormValues {
  return {
    title: task.title,
    description: task.description,
    status: task.status,
    assigneeId: task.assignee_id,
  }
}

export default function TaskModal({
  heading,
  initialValues,
  users,
  onSubmit,
  onDelete,
  onClose,
}: TaskModalProps) {
  const [values, setValues] = useState<TaskFormValues>(initialValues)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  function update<K extends keyof TaskFormValues>(key: K, value: TaskFormValues[K]) {
    setValues((prev) => ({ ...prev, [key]: value }))
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault()

    if (values.title.trim().length === 0) {
      setError('Введите название задачи')
      return
    }

    setPending(true)
    setError(null)
    try {
      await onSubmit({ ...values, title: values.title.trim() })
      onClose()
    } catch (submitError) {
      setError(getErrorMessage(submitError))
    } finally {
      setPending(false)
    }
  }

  async function handleDelete() {
    if (!onDelete) {
      return
    }
    setPending(true)
    setError(null)
    try {
      await onDelete()
      onClose()
    } catch (deleteError) {
      setError(getErrorMessage(deleteError))
    } finally {
      setPending(false)
    }
  }

  return (
    <div className={styles.overlay} onClick={onClose}>
      <form
        className={styles.modal}
        onClick={(event) => event.stopPropagation()}
        onSubmit={handleSubmit}
      >
        <h3 className={styles.heading}>{heading}</h3>

        <label className={styles.label}>
          Название
          <input
            className={styles.input}
            value={values.title}
            onChange={(event) => update('title', event.target.value)}
            placeholder="Что нужно сделать"
            maxLength={120}
            autoFocus
          />
        </label>

        <label className={styles.label}>
          Описание
          <textarea
            className={styles.textarea}
            value={values.description}
            onChange={(event) => update('description', event.target.value)}
            placeholder="Детали задачи (необязательно)"
            rows={3}
          />
        </label>

        <div className={styles.row}>
          <label className={styles.label}>
            Колонка
            <select
              className={styles.input}
              value={values.status}
              onChange={(event) => update('status', event.target.value as TaskStatus)}
            >
              {TASK_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_TITLES[status]}
                </option>
              ))}
            </select>
          </label>

          <label className={styles.label}>
            Исполнитель
            <select
              className={styles.input}
              value={values.assigneeId === null ? '' : String(values.assigneeId)}
              onChange={(event) =>
                update('assigneeId', event.target.value === '' ? null : Number(event.target.value))
              }
            >
              <option value="">— не назначен —</option>
              {users.map((user) => (
                <option key={user.id} value={user.id}>
                  {user.username}
                </option>
              ))}
            </select>
          </label>
        </div>

        {error && <p className={styles.error}>{error}</p>}

        <div className={styles.buttons}>
          {onDelete && (
            <button type="button" className={styles.deleteButton} onClick={handleDelete} disabled={pending}>
              Удалить
            </button>
          )}
          <span className={styles.spacer} />
          <button type="button" className={styles.cancelButton} onClick={onClose}>
            Отмена
          </button>
          <button type="submit" className={styles.saveButton} disabled={pending}>
            {pending ? 'Сохраняем…' : 'Сохранить'}
          </button>
        </div>
      </form>
    </div>
  )
}
