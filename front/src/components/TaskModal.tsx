import { useState } from 'react'
import type { Photo, Task, TaskStatus, User } from '../types'
import { STATUS_TITLES, TASK_STATUSES } from '../types'
import { getErrorMessage } from '../api/client'
import TaskAttachments from './TaskAttachments'
import styles from './TaskModal.module.css'

export interface TaskFormValues {
  title: string
  description: string
  status: TaskStatus
  assigneeIds: number[]
}

interface TaskModalProps {
  heading: string
  initialValues: TaskFormValues
  users: User[]
  onSubmit: (values: TaskFormValues) => Promise<void>
  onDelete?: () => Promise<void>
  onClose: () => void
  taskId?: number
  attachments?: Photo[]
  onAttachmentAdded?: (photo: Photo) => void
  onAttachmentRemoved?: (photoId: number) => void
}

export function emptyTaskForm(status: TaskStatus): TaskFormValues {
  return { title: '', description: '', status, assigneeIds: [] }
}

export function taskToForm(task: Task): TaskFormValues {
  return {
    title: task.title,
    description: task.description,
    status: task.status,
    assigneeIds: task.assignees.map((user) => user.id),
  }
}

export default function TaskModal({
  heading,
  initialValues,
  users,
  onSubmit,
  onDelete,
  onClose,
  taskId,
  attachments,
  onAttachmentAdded,
  onAttachmentRemoved,
}: TaskModalProps) {
  const [values, setValues] = useState<TaskFormValues>(initialValues)
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  function update<K extends keyof TaskFormValues>(key: K, value: TaskFormValues[K]) {
    setValues((prev) => ({ ...prev, [key]: value }))
  }

  function toggleAssignee(userId: number, checked: boolean) {
    setValues((prev) => ({
      ...prev,
      assigneeIds: checked
        ? [...prev.assigneeIds, userId]
        : prev.assigneeIds.filter((id) => id !== userId),
    }))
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
            placeholder="Детали задачи"
            rows={3}
          />
        </label>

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

        <fieldset className={styles.assignees}>
          <legend className={styles.legend}>Исполнители</legend>

          {users.map((user) => (
            <label key={user.id} className={styles.checkboxRow}>
              <input
                type="checkbox"
                checked={values.assigneeIds.includes(user.id)}
                onChange={(event) => toggleAssignee(user.id, event.target.checked)}
              />
              <span>@{user.username}</span>
            </label>
          ))}
        </fieldset>

        {taskId !== undefined && onAttachmentAdded && onAttachmentRemoved && (
          <TaskAttachments
            taskId={taskId}
            attachments={attachments ?? []}
            onAdded={onAttachmentAdded}
            onRemoved={onAttachmentRemoved}
          />
        )}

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
