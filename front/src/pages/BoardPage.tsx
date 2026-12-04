import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { addBoardMember, getBoard, getBoardMembers, removeBoardMember } from '../api/boards'
import { getErrorMessage } from '../api/client'
import { getPhotos } from '../api/photos'
import { createTask, deleteTask, getTasks, updateTask } from '../api/tasks'
import MembersPanel from '../components/MembersPanel'
import PhotoStrip from '../components/PhotoStrip'
import { ErrorBox, Loader } from '../components/Status'
import TaskCard from '../components/TaskCard'
import TaskModal, { emptyTaskForm, taskToForm, type TaskFormValues } from '../components/TaskModal'
import { useBoardSocket } from '../hooks/useBoardSocket'
import { STATUS_TITLES, TASK_STATUSES } from '../types'
import type { Board, Photo, ServerEvent, Task, TaskStatus, User } from '../types'
import styles from './BoardPage.module.css'

type PageState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; board: Board; tasks: Task[]; photos: Photo[]; members: User[] }

type ModalState = { mode: 'create'; status: TaskStatus } | { mode: 'edit'; task: Task }

export default function BoardPage() {
  const { boardId: boardIdParam } = useParams<{ boardId: string }>()
  const boardId = Number(boardIdParam)
  const isValidId = Number.isInteger(boardId) && boardId > 0

  const [page, setPage] = useState<PageState>({ status: 'loading' })
  const [reloadKey, setReloadKey] = useState(0)
  const [modal, setModal] = useState<ModalState | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [draggedTaskId, setDraggedTaskId] = useState<number | null>(null)
  const [dragOverStatus, setDragOverStatus] = useState<TaskStatus | null>(null)

  useEffect(() => {
    if (!isValidId) {
      setPage({ status: 'error', message: 'В адресе указан некорректный номер доски.' })
      return
    }

    let cancelled = false
    setPage({ status: 'loading' })

    Promise.all([getBoard(boardId), getTasks(boardId), getPhotos(boardId), getBoardMembers(boardId)])
      .then(([board, tasks, photos, members]) => {
        if (!cancelled) {
          setPage({ status: 'ready', board, tasks, photos, members })
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setPage({ status: 'error', message: getErrorMessage(error) })
        }
      })

    return () => {
      cancelled = true
    }
  }, [boardId, isValidId, reloadKey])

  function handleSocketEvent(event: ServerEvent) {
    if (event.type === 'error') {
      setActionError(event.message)
      return
    }

    setPage((previous) => {
      if (previous.status !== 'ready') {
        return previous
      }

      switch (event.type) {
        case 'task_created':
        case 'task_updated':
          return { ...previous, tasks: putTask(previous.tasks, event.task) }
        case 'task_deleted':
          return { ...previous, tasks: previous.tasks.filter((task) => task.id !== event.task_id) }
        case 'photo_added':
          return { ...previous, photos: putPhoto(previous.photos, event.photo) }
        default:
          return previous
      }
    })
  }

  const socket = useBoardSocket(isValidId ? boardId : null, handleSocketEvent)

  function applyTask(task: Task) {
    setPage((previous) =>
      previous.status === 'ready' ? { ...previous, tasks: putTask(previous.tasks, task) } : previous,
    )
  }

  function applyPhoto(photo: Photo) {
    setPage((previous) =>
      previous.status === 'ready' ? { ...previous, photos: putPhoto(previous.photos, photo) } : previous,
    )
  }

  function applyAttachmentAdded(taskId: number, photo: Photo) {
    setPage((previous) =>
      previous.status === 'ready'
        ? {
            ...previous,
            tasks: previous.tasks.map((task) =>
              task.id === taskId
                ? {
                    ...task,
                    attachments: [
                      photo,
                      ...task.attachments.filter((item) => item.id !== photo.id),
                    ],
                  }
                : task,
            ),
          }
        : previous,
    )
  }

  function applyAttachmentRemoved(taskId: number, photoId: number) {
    setPage((previous) =>
      previous.status === 'ready'
        ? {
            ...previous,
            tasks: previous.tasks.map((task) =>
              task.id === taskId
                ? { ...task, attachments: task.attachments.filter((item) => item.id !== photoId) }
                : task,
            ),
          }
        : previous,
    )
  }

  async function handleDrop(status: TaskStatus) {
    const taskId = draggedTaskId
    setDraggedTaskId(null)
    setDragOverStatus(null)

    if (taskId === null || page.status !== 'ready') {
      return
    }
    const task = page.tasks.find((item) => item.id === taskId)
    if (!task || task.status === status) {
      return
    }

    const positions = page.tasks.filter((item) => item.status === status).map((item) => item.position)
    const nextPosition = (positions.length > 0 ? Math.max(...positions) : 0) + 1

    applyTask({ ...task, status, position: nextPosition })
    setActionError(null)

    try {
      const updated = await updateTask(taskId, { status, position: nextPosition })
      applyTask(updated)
    } catch (error) {
      setActionError(getErrorMessage(error))
      setReloadKey((key) => key + 1)
    }
  }

  async function handleModalSubmit(values: TaskFormValues) {
    if (page.status !== 'ready' || modal === null) {
      return
    }
    setActionError(null)

    if (modal.mode === 'create') {
      applyTask(
        await createTask(boardId, {
          title: values.title,
          description: values.description,
          status: values.status,
          assignee_ids: values.assigneeIds,
        }),
      )
      return
    }

    applyTask(
      await updateTask(modal.task.id, {
        title: values.title,
        description: values.description,
        status: values.status,
        assignee_ids: values.assigneeIds,
      }),
    )
  }

  async function handleModalDelete() {
    if (modal === null || modal.mode !== 'edit') {
      return
    }
    const taskId = modal.task.id
    await deleteTask(taskId)
    setPage((previous) =>
      previous.status === 'ready'
        ? { ...previous, tasks: previous.tasks.filter((task) => task.id !== taskId) }
        : previous,
    )
  }

  function applyMembers(members: User[]) {
    setPage((previous) => (previous.status === 'ready' ? { ...previous, members } : previous))
  }

  async function handleAddMember(username: string) {
    await addBoardMember(boardId, username)
    applyMembers(await getBoardMembers(boardId))
  }

  async function handleRemoveMember(userId: number) {
    await removeBoardMember(boardId, userId)
    applyMembers(await getBoardMembers(boardId))
  }

  if (page.status === 'loading') {
    return <Loader text="Загружаем доску…" />
  }

  if (page.status === 'error') {
    return (
      <div>
        <Link to="/boards" className={styles.backLink}>
          ← Все доски
        </Link>
        <ErrorBox message={page.message} onRetry={() => setReloadKey((key) => key + 1)} />
      </div>
    )
  }

  const { board, tasks, photos, members } = page

  const modalTask =
    modal?.mode === 'edit' ? (tasks.find((item) => item.id === modal.task.id) ?? modal.task) : null

  const socketLabel = {
    connecting: 'подключаемся…',
    open: 'live-обновления включены',
    closed: 'нет связи — обновите страницу',
  }[socket.status]

  return (
    <div>
      <Link to="/boards" className={styles.backLink}>
        ← Все доски
      </Link>

      <div className={styles.boardHeader}>
        <div>
          <h1 className={styles.boardTitle}>{board.title}</h1>
          <p className={styles.boardMeta}>
            владелец: {board.owner_username} · участников: {members.length} · задач: {tasks.length} ·
            вложений: {photos.length}
          </p>
        </div>

        <div className={styles.liveInfo}>
          <span
            className={`${styles.statusDot} ${
              socket.status === 'open' ? styles.statusOpen : styles.statusClosed
            }`}
          />
          <span className={styles.statusText}>{socketLabel}</span>
          {socket.viewers.length > 0 && (
            <span className={styles.viewers}>смотрят: {socket.viewers.join(', ')}</span>
          )}
        </div>
      </div>

      {actionError && <p className={styles.actionError}>{actionError}</p>}

      <MembersPanel
        board={board}
        members={members}
        onAdd={handleAddMember}
        onRemove={handleRemoveMember}
      />

      <div className={styles.columns}>
        {TASK_STATUSES.map((status) => {
          const columnTasks = tasks
            .filter((task) => task.status === status)
            .sort((first, second) => first.position - second.position)

          return (
            <section
              key={status}
              className={dragOverStatus === status ? styles.columnActive : styles.column}
              onDragOver={(event) => {
                event.preventDefault()
                setDragOverStatus(status)
              }}
              onDragLeave={() => setDragOverStatus(null)}
              onDrop={() => handleDrop(status)}
            >
              <header className={styles.columnHeader}>
                <h3 className={styles.columnTitle}>{STATUS_TITLES[status]}</h3>
                <span className={styles.columnCount}>{columnTasks.length}</span>
              </header>

              <div className={styles.cards}>
                {columnTasks.map((task) => (
                  <TaskCard
                    key={task.id}
                    task={task}
                    onOpen={() => setModal({ mode: 'edit', task })}
                    onDragStart={() => setDraggedTaskId(task.id)}
                  />
                ))}
              </div>

              <button
                type="button"
                className={styles.addButton}
                onClick={() => setModal({ mode: 'create', status })}
              >
                + Задача
              </button>
            </section>
          )
        })}
      </div>

      <PhotoStrip boardId={boardId} photos={photos} onUploaded={(photo) => applyPhoto(photo)} />

      {modal && (
        <TaskModal
          key={modal.mode === 'create' ? `create-${modal.status}` : `edit-${modal.task.id}`}
          heading={modal.mode === 'create' ? `Новая задача — ${STATUS_TITLES[modal.status]}` : 'Изменить задачу'}
          initialValues={
            modal.mode === 'create'
              ? emptyTaskForm(modal.status)
              : taskToForm(modalTask ?? modal.task)
          }
          users={members}
          onSubmit={handleModalSubmit}
          onDelete={modal.mode === 'edit' ? handleModalDelete : undefined}
          onClose={() => setModal(null)}
          taskId={modalTask?.id}
          attachments={modalTask?.attachments}
          onAttachmentAdded={(photo) => modalTask && applyAttachmentAdded(modalTask.id, photo)}
          onAttachmentRemoved={(photoId) => modalTask && applyAttachmentRemoved(modalTask.id, photoId)}
        />
      )}
    </div>
  )
}

function putTask(tasks: Task[], incoming: Task): Task[] {
  const exists = tasks.some((task) => task.id === incoming.id)
  return exists ? tasks.map((task) => (task.id === incoming.id ? incoming : task)) : [...tasks, incoming]
}

function putPhoto(photos: Photo[], incoming: Photo): Photo[] {
  return [incoming, ...photos.filter((photo) => photo.id !== incoming.id)]
}
