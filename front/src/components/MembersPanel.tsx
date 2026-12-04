// Участники доски: кто имеет к ней доступ.
// Доска приватная — владелец добавляет людей по логину и может удалять их.
// Остальные участники видят только список.

import { useState } from 'react'
import { getErrorMessage } from '../api/client'
import { useAuthStore } from '../store/auth'
import type { Board, User } from '../types'
import styles from './MembersPanel.module.css'

interface MembersPanelProps {
  board: Board
  members: User[]
  onAdd: (username: string) => Promise<void>
  onRemove: (userId: number) => Promise<void>
}

export default function MembersPanel({ board, members, onAdd, onRemove }: MembersPanelProps) {
  const currentUser = useAuthStore((state) => state.user)
  const isOwner = currentUser?.id === board.owner_id

  const [username, setUsername] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleAdd(event: React.FormEvent) {
    event.preventDefault()

    if (username.trim().length === 0) {
      setError('Введите логин пользователя')
      return
    }

    setPending(true)
    setError(null)
    try {
      await onAdd(username.trim())
      setUsername('')
    } catch (addError) {
      setError(getErrorMessage(addError))
    } finally {
      setPending(false)
    }
  }

  async function handleRemove(member: User) {
    setError(null)
    try {
      await onRemove(member.id)
    } catch (removeError) {
      setError(getErrorMessage(removeError))
    }
  }

  return (
    <section className={styles.panel}>
      <div className={styles.header}>
        <h3 className={styles.heading}>Участники доски</h3>
        <span className={styles.hint}>Доска приватная: доступ есть только у этих людей</span>
      </div>

      <ul className={styles.list}>
        {members.map((member) => {
          const isBoardOwner = member.id === board.owner_id

          return (
            <li key={member.id} className={styles.member}>
              <span className={styles.avatar}>{member.username.slice(0, 1).toUpperCase()}</span>
              <span className={styles.name}>@{member.username}</span>

              {isBoardOwner && <span className={styles.ownerBadge}>владелец</span>}

              {isOwner && !isBoardOwner && (
                <button
                  type="button"
                  className={styles.removeButton}
                  onClick={() => handleRemove(member)}
                  title={`Убрать @${member.username} из доски`}
                >
                  ×
                </button>
              )}
            </li>
          )
        })}
      </ul>

      {isOwner && (
        <form className={styles.addForm} onSubmit={handleAdd}>
          <input
            className={styles.input}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="логин пользователя"
            maxLength={24}
          />
          <button className={styles.addButton} type="submit" disabled={pending}>
            {pending ? 'Добавляем…' : 'Добавить в доску'}
          </button>
        </form>
      )}

      {error && <p className={styles.error}>{error}</p>}

      {!isOwner && <p className={styles.note}>Добавлять и удалять участников может только владелец доски.</p>}
    </section>
  )
}
