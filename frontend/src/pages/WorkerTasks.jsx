import React, { useState, useEffect, useCallback, useMemo } from 'react'
import { ClipboardList, Plus, Check, X, AlertCircle, ChevronDown, ChevronUp, Edit, User, Phone, Mail, Trash2, Ban, Link, Unlink, ShoppingCart, Package, StickyNote, Play, RotateCcw, CheckCircle, Circle, Brush, Wheat, Wrench, TreeDeciduous, Hammer, ArrowUp, ArrowDown, Archive, Inbox, ListOrdered } from 'lucide-react'
import { getWorkers, getWorker, createWorker, updateWorker, deleteWorker, getWorkerTasks, completeWorkerTask, uncompleteWorkerTask, blockWorkerTask, unblockWorkerTask, updateWorkerNote, startWorkerTask, stopWorkerTask, getAssignableTasks, assignTaskToWorker, unassignTaskFromWorker, reorderWorkerTasks, toggleWorkerTaskBacklog, getWorkerSupplyRequests, createSupplyRequest, updateSupplyRequest, deleteSupplyRequest } from '../services/api'
import WorkerVisitTasksTab from '../components/team/WorkerVisitTasksTab'
import { format } from 'date-fns'
import { formatPhoneNumber, displayPhone } from '../services/formatPhone'
import { useSettings } from '../contexts/SettingsContext'
import EventModal from '../components/EventModal'
import MottoDisplay from '../components/MottoDisplay'
import enTranslations from '../locales/en.json'
import esTranslations from '../locales/es.json'

const translations = { en: enTranslations, es: esTranslations }

// Role icons mapped to Lucide components
const ROLE_ICON_COMPONENTS = {
  maid: Brush,
  'farm hand': Wheat,
  contractor: Wrench,
  landscaper: TreeDeciduous,
  handyman: Hammer,
  helper: User,
}

function WorkerTasks() {
  const { formatTime } = useSettings()
  const [workers, setWorkers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedWorker, setSelectedWorker] = useState(null)
  const [workerTasks, setWorkerTasks] = useState([])
  const [tasksLoading, setTasksLoading] = useState(false)
  const [showAddWorker, setShowAddWorker] = useState(false)
  const [editingWorker, setEditingWorker] = useState(null)
  const [expandedTask, setExpandedTask] = useState(null)
  const [completeModal, setCompleteModal] = useState(null)
  const [blockModal, setBlockModal] = useState(null)
  const [includeCompleted, setIncludeCompleted] = useState(false)
  const [showAssignModal, setShowAssignModal] = useState(false)
  const [assignableTasks, setAssignableTasks] = useState([])
  const [assignableLoading, setAssignableLoading] = useState(false)

  const [workerFormData, setWorkerFormData] = useState({
    name: '',
    role: '',
    phone: '',
    email: '',
    notes: '',
    language: 'en',
  })

  const [showEventModal, setShowEventModal] = useState(false)
  const [editingTask, setEditingTask] = useState(null)

  const [completeNote, setCompleteNote] = useState('')
  const [blockReason, setBlockReason] = useState('')
  const [noteModal, setNoteModal] = useState(null)
  const [workerNoteText, setWorkerNoteText] = useState('')

  // Backlog state
  const [showBacklog, setShowBacklog] = useState(true)

  // Supply request state
  const [supplyRequests, setSupplyRequests] = useState([])
  const [showSupplyModal, setShowSupplyModal] = useState(false)
  const [supplyFormData, setSupplyFormData] = useState({ item_name: '', quantity: 1, notes: '' })
  const [viewMode, setViewMode] = useState('tasks') // 'tasks' or 'supplies'
  const [editingSupplyRequest, setEditingSupplyRequest] = useState(null)

  // Translation helper - uses selected worker's language
  const lang = selectedWorker?.language || 'en'
  const t = useMemo(() => {
    const strings = translations[lang]?.workerTasks || translations.en.workerTasks
    return (key) => {
      const keys = key.split('.')
      let value = strings
      for (const k of keys) {
        value = value?.[k]
      }
      return value || key
    }
  }, [lang])

  const fetchWorkers = useCallback(async () => {
    try {
      const response = await getWorkers()
      setWorkers(response.data)
      setError(null)
      // Auto-select first worker if none selected
      if (response.data.length > 0 && !selectedWorker) {
        setSelectedWorker(response.data[0])
      }
    } catch (err) {
      console.error('Failed to fetch workers:', err)
      setError('Failed to load workers')
    } finally {
      setLoading(false)
    }
  }, [selectedWorker])

  const fetchWorkerTasks = useCallback(async (workerId) => {
    if (!workerId) return
    setTasksLoading(true)
    try {
      const response = await getWorkerTasks(workerId, { include_completed: includeCompleted })
      setWorkerTasks(response.data)
    } catch (err) {
      console.error('Failed to fetch worker tasks:', err)
    } finally {
      setTasksLoading(false)
    }
  }, [includeCompleted])

  const fetchSupplyRequests = useCallback(async (workerId) => {
    if (!workerId) return
    try {
      const response = await getWorkerSupplyRequests(workerId, { include_completed: includeCompleted })
      setSupplyRequests(response.data)
    } catch (err) {
      console.error('Failed to fetch supply requests:', err)
    }
  }, [includeCompleted])

  useEffect(() => {
    fetchWorkers()
  }, [])

  useEffect(() => {
    if (selectedWorker) {
      fetchWorkerTasks(selectedWorker.id)
      fetchSupplyRequests(selectedWorker.id)
    }
  }, [selectedWorker, includeCompleted, fetchWorkerTasks, fetchSupplyRequests])

  const handleAddWorker = async (e) => {
    e.preventDefault()
    try {
      if (editingWorker) {
        await updateWorker(editingWorker.id, workerFormData)
      } else {
        const response = await createWorker(workerFormData)
        setSelectedWorker(response.data)
      }
      setShowAddWorker(false)
      setEditingWorker(null)
      resetWorkerForm()
      fetchWorkers()
    } catch (err) {
      console.error('Failed to save worker:', err)
    }
  }

  const handleDeleteWorker = async (workerId) => {
    if (!confirm('Deactivate this worker? Their assigned tasks will remain but can be reassigned.')) return
    try {
      await deleteWorker(workerId)
      if (selectedWorker?.id === workerId) {
        setSelectedWorker(null)
        setWorkerTasks([])
      }
      await fetchWorkers()
    } catch (err) {
      console.error('Failed to delete worker:', err)
      alert('Failed to deactivate worker: ' + (err.response?.data?.detail || err.message || 'Unknown error'))
    }
  }

  const handleTaskSaved = () => {
    // Refresh tasks after EventModal saves
    setEditingTask(null)
    if (selectedWorker) {
      fetchWorkerTasks(selectedWorker.id)
      fetchWorkers()
    }
  }

  const handleEditTask = (task) => {
    setEditingTask(task)
    setShowEventModal(true)
  }

  const handleCompleteTask = async () => {
    if (!completeModal || !selectedWorker) return
    try {
      await completeWorkerTask(selectedWorker.id, completeModal.id, completeNote || null)
      setCompleteModal(null)
      setCompleteNote('')
      fetchWorkerTasks(selectedWorker.id)
      fetchWorkers()
    } catch (err) {
      console.error('Failed to complete task:', err)
    }
  }

  const handleBlockTask = async () => {
    if (!blockModal || !selectedWorker || !blockReason.trim()) return
    try {
      await blockWorkerTask(selectedWorker.id, blockModal.id, blockReason)
      setBlockModal(null)
      setBlockReason('')
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to block task:', err)
    }
  }

  const handleUnblockTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await unblockWorkerTask(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to unblock task:', err)
    }
  }

  const openAssignModal = async () => {
    setAssignableLoading(true)
    setShowAssignModal(true)
    try {
      const response = await getAssignableTasks()
      setAssignableTasks(response.data)
    } catch (err) {
      console.error('Failed to fetch assignable tasks:', err)
    } finally {
      setAssignableLoading(false)
    }
  }

  const handleAssignTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await assignTaskToWorker(selectedWorker.id, taskId)
      // Remove from assignable list
      setAssignableTasks(prev => prev.filter(t => t.id !== taskId))
      fetchWorkerTasks(selectedWorker.id)
      fetchWorkers()
    } catch (err) {
      console.error('Failed to assign task:', err)
    }
  }

  const handleUnassignTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await unassignTaskFromWorker(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
      fetchWorkers()
    } catch (err) {
      console.error('Failed to unassign task:', err)
    }
  }

  const openNoteModal = (task) => {
    setNoteModal(task)
    setWorkerNoteText(task.worker_note || '')
  }

  const handleSaveNote = async () => {
    if (!noteModal || !selectedWorker) return
    try {
      await updateWorkerNote(selectedWorker.id, noteModal.id, workerNoteText)
      setNoteModal(null)
      setWorkerNoteText('')
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to save note:', err)
    }
  }

  const handleStartTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await startWorkerTask(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to start task:', err)
    }
  }

  const handleRevertTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await stopWorkerTask(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to revert task:', err)
    }
  }

  const handleQuickComplete = async (taskId, e) => {
    e.stopPropagation()
    if (!selectedWorker) return
    try {
      await completeWorkerTask(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to complete task:', err)
    }
  }

  const handleToggleBacklog = async (taskId) => {
    if (!selectedWorker) return
    try {
      await toggleWorkerTaskBacklog(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to toggle backlog:', err)
    }
  }

  const handleMoveTask = async (taskId, direction, isBacklog) => {
    if (!selectedWorker) return
    const list = workerTasks.filter(t => (t.is_backlog || false) === isBacklog && !t.is_completed)
    const idx = list.findIndex(t => t.id === taskId)
    if (idx === -1) return
    const newIdx = direction === 'up' ? idx - 1 : idx + 1
    if (newIdx < 0 || newIdx >= list.length) return

    const reordered = [...list]
    const [moved] = reordered.splice(idx, 1)
    reordered.splice(newIdx, 0, moved)

    // Optimistic UI update
    const taskIds = reordered.map(t => t.id)
    const updatedTasks = workerTasks.map(t => {
      const orderIdx = taskIds.indexOf(t.id)
      if (orderIdx !== -1) return { ...t, sort_order: orderIdx }
      return t
    })
    setWorkerTasks(updatedTasks)

    try {
      await reorderWorkerTasks(selectedWorker.id, taskIds)
    } catch (err) {
      console.error('Failed to reorder tasks:', err)
      fetchWorkerTasks(selectedWorker.id) // Revert on error
    }
  }

  const handleUncompleteTask = async (taskId) => {
    if (!selectedWorker) return
    try {
      await uncompleteWorkerTask(selectedWorker.id, taskId)
      fetchWorkerTasks(selectedWorker.id)
    } catch (err) {
      console.error('Failed to uncomplete task:', err)
    }
  }

  const handleAddSupplyRequest = async (e) => {
    e.preventDefault()
    if (!selectedWorker || !supplyFormData.item_name.trim()) return
    try {
      await createSupplyRequest({
        worker_id: selectedWorker.id,
        item_name: supplyFormData.item_name.trim(),
        quantity: supplyFormData.quantity || 1,
        notes: supplyFormData.notes?.trim() || null
      })
      setShowSupplyModal(false)
      setSupplyFormData({ item_name: '', quantity: 1, notes: '' })
      fetchSupplyRequests(selectedWorker.id)
    } catch (err) {
      console.error('Failed to create supply request:', err)
    }
  }

  const handleDeleteSupplyRequest = async (requestId) => {
    if (!confirm('Delete this supply request?')) return
    try {
      await deleteSupplyRequest(requestId)
      fetchSupplyRequests(selectedWorker.id)
    } catch (err) {
      console.error('Failed to delete supply request:', err)
    }
  }

  const handleUpdateSupplyStatus = async (requestId, newStatus) => {
    try {
      await updateSupplyRequest(requestId, { status: newStatus })
      fetchSupplyRequests(selectedWorker.id)
    } catch (err) {
      console.error('Failed to update supply request status:', err)
    }
  }

  const handleEditSupplyRequest = async (e) => {
    e.preventDefault()
    if (!editingSupplyRequest || !supplyFormData.item_name.trim()) return
    try {
      await updateSupplyRequest(editingSupplyRequest.id, {
        item_name: supplyFormData.item_name.trim(),
        quantity: supplyFormData.quantity || 1,
        notes: supplyFormData.notes?.trim() || null
      })
      setEditingSupplyRequest(null)
      setShowSupplyModal(false)
      setSupplyFormData({ item_name: '', quantity: 1, notes: '' })
      fetchSupplyRequests(selectedWorker.id)
    } catch (err) {
      console.error('Failed to update supply request:', err)
    }
  }

  const startEditSupplyRequest = (request) => {
    setEditingSupplyRequest(request)
    setSupplyFormData({
      item_name: request.item_name,
      quantity: request.quantity,
      notes: request.notes || ''
    })
    setShowSupplyModal(true)
  }

  const getStatusColor = (status) => {
    switch (status) {
      case 'pending': return 'bg-amber-900/50 text-amber-300 border-amber-500/50'
      case 'approved': return 'bg-blue-900/50 text-blue-300 border-blue-500/50'
      case 'purchased': return 'bg-purple-900/50 text-purple-300 border-purple-500/50'
      case 'delivered': return 'bg-green-900/50 text-green-300 border-green-500/50'
      case 'denied': return 'bg-red-900/50 text-red-300 border-red-500/50'
      default: return 'bg-surface-soft text-secondary border-strong/50'
    }
  }

  // Status label now uses translation - pass t function
  const getStatusLabel = (status, t) => {
    return t(`supply.status.${status}`) || status
  }

  const startEditWorker = (worker) => {
    setEditingWorker(worker)
    setWorkerFormData({
      name: worker.name,
      role: worker.role || '',
      phone: worker.phone || '',
      email: worker.email || '',
      notes: worker.notes || '',
      language: worker.language || 'en',
    })
    setShowAddWorker(true)
  }

  const resetWorkerForm = () => {
    setWorkerFormData({
      name: '',
      role: '',
      phone: '',
      email: '',
      notes: '',
      language: 'en',
    })
  }


  const getRoleIcon = (role, size = 'text-base') => {
    const iconClass = size === 'text-3xl' ? 'w-8 h-8' : 'w-5 h-5'
    const iconStyle = { color: 'var(--color-text-muted)' }
    if (!role) return <User className={`inline ${iconClass}`} style={iconStyle} />
    const normalized = role.toLowerCase()
    const IconComponent = ROLE_ICON_COMPONENTS[normalized] || User
    return <IconComponent className={`inline ${iconClass}`} style={iconStyle} />
  }

  const getPriorityLabel = (priority) => {
    switch (priority) {
      case 1: return { label: 'High', class: 'text-red-400' }
      case 2: return { label: 'Medium', class: 'text-yellow-400' }
      case 3: return { label: 'Low', class: 'text-green-400' }
      default: return { label: 'Medium', class: 'text-yellow-400' }
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-farm-green"></div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="flex items-center gap-3 flex-shrink-0">
          <ClipboardList className="w-8 h-8 text-farm-green" />
          <h1 className="text-2xl font-bold">{t('pageTitle')}</h1>
        </div>
        <MottoDisplay />
        {/* Spacer to balance the layout */}
        <div className="w-32 flex-shrink-0"></div>
      </div>

      {error && (
        <div className="bg-red-500/20 border border-red-500 rounded-lg p-4 text-red-400">
          {error}
        </div>
      )}

      {/* Worker Tabs */}
      <div className="flex flex-wrap gap-2 pb-2 border-b border-subtle">
        {workers.map(worker => (
          <button
            key={worker.id}
            onClick={() => setSelectedWorker(worker)}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
              selectedWorker?.id === worker.id
                ? 'bg-farm-green text-white'
                : 'bg-surface-soft text-secondary hover:bg-surface-hover'
            }`}
          >
            <span>{getRoleIcon(worker.role)}</span>
            <span>{worker.name}</span>
            {worker.task_count > 0 && (
              <span className={`text-xs px-1.5 py-0.5 rounded-full ${
                selectedWorker?.id === worker.id ? 'bg-white/20' : 'bg-surface-hover'
              }`}>
                {worker.task_count}
              </span>
            )}
          </button>
        ))}
        <button
          onClick={() => { setShowAddWorker(true); setEditingWorker(null); resetWorkerForm(); }}
          className="flex items-center gap-2 px-4 py-2 bg-surface border border-dashed border rounded-lg text-muted hover:border-farm-green hover:text-farm-green"
        >
          <Plus className="w-4 h-4" />
          {t('addWorker')}
        </button>
      </div>

      {/* Selected Worker Content */}
      {selectedWorker ? (
        <div className="space-y-4">
          {/* Worker Info Bar - stacks on mobile */}
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between bg-surface rounded-lg p-3 sm:p-4 gap-2 sm:gap-0">
            <div className="flex items-center gap-2 sm:gap-4 flex-wrap">
              <span className="text-2xl sm:text-3xl">{getRoleIcon(selectedWorker.role, 'text-2xl sm:text-3xl')}</span>
              <div className="min-w-0">
                <h2 className="text-lg sm:text-xl font-bold truncate">{selectedWorker.name}</h2>
                <p className="text-muted text-xs sm:text-sm">{selectedWorker.role || 'No role specified'}</p>
              </div>
              {selectedWorker.phone && (
                <div className="flex items-center gap-1 text-xs sm:text-sm text-muted">
                  <Phone className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
                  <span className="hidden sm:inline">{displayPhone(selectedWorker.phone)}</span>
                  <span className="sm:hidden">{selectedWorker.phone.slice(-4)}</span>
                </div>
              )}
              {selectedWorker.email && (
                <div className="hidden sm:flex items-center gap-1 text-sm text-muted">
                  <Mail className="w-4 h-4" />
                  {selectedWorker.email}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 self-end sm:self-auto">
              <button
                onClick={() => startEditWorker(selectedWorker)}
                className="p-2 rounded-lg"
                style={{ color: 'var(--color-blue-600)' }}
                title="Edit Worker"
              >
                <Edit className="w-5 h-5" />
              </button>
              <button
                onClick={() => handleDeleteWorker(selectedWorker.id)}
                className="p-2 text-red-400 hover:bg-red-400/20 rounded-lg"
                title="Deactivate Worker"
              >
                <Trash2 className="w-5 h-5" />
              </button>
            </div>
          </div>

          {/* View Mode Toggle */}
          <div className="flex gap-2 bg-surface rounded-lg p-1 w-fit flex-wrap">
            <button
              onClick={() => setViewMode('tasks')}
              className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
                viewMode === 'tasks' ? 'bg-farm-green text-white' : 'text-muted hover:text-white'
              }`}
            >
              <ClipboardList className="w-4 h-4" />
              {t('tasks')}
            </button>
            <button
              onClick={() => setViewMode('supplies')}
              className={`flex items-center gap-2 px-4 py-2 rounded-lg transition-colors ${
                viewMode === 'supplies' ? 'bg-farm-green text-white' : 'text-muted hover:text-white'
              }`}
            >
              <ShoppingCart className="w-4 h-4" />
              {t('supplyRequests')}
              {supplyRequests.length > 0 && (
                <span className={`text-xs px-1.5 py-0.5 rounded-full ${
                  viewMode === 'supplies' ? 'bg-white/20' : 'bg-surface-hover'
                }`}>
                  {supplyRequests.filter(r => r.status === 'pending').length}
                </span>
              )}
            </button>
          </div>

          {/* Tasks Section - Visit Tasks Component */}
          {viewMode === 'tasks' && (
            <WorkerVisitTasksTab worker={selectedWorker} />
          )}

          {/* Supply Requests Section */}
          {viewMode === 'supplies' && (
          <>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <h3 className="text-lg font-semibold">{t('supply.requestsFrom')} {selectedWorker.name}</h3>
              <label className="flex items-center gap-2 text-sm text-muted">
                <input
                  type="checkbox"
                  checked={includeCompleted}
                  onChange={(e) => setIncludeCompleted(e.target.checked)}
                  className="w-4 h-4 rounded"
                />
                {t('showCompleted')}
              </label>
            </div>
            <button
              onClick={() => setShowSupplyModal(true)}
              className="flex items-center gap-2 px-4 py-2 bg-farm-green text-white rounded-lg hover:bg-farm-green-light"
            >
              <Plus className="w-4 h-4" />
              {t('supply.requestSupply')}
            </button>
          </div>

          {supplyRequests.length > 0 ? (
            <div className="space-y-2">
              {supplyRequests.map(request => (
                <div
                  key={request.id}
                  className={`bg-surface rounded-lg p-4 ${
                    request.status === 'delivered' || request.status === 'denied' ? 'opacity-60' : ''
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <Package className="w-5 h-5 text-muted" />
                      <div>
                        <span className="font-medium">{request.item_name}</span>
                        {request.quantity > 1 && (
                          <span className="ml-2 text-muted">x{request.quantity}</span>
                        )}
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className={`px-2 py-1 text-xs rounded border ${getStatusColor(request.status)}`}>
                        {getStatusLabel(request.status, t)}
                      </span>
                    </div>
                  </div>
                  {request.notes && (
                    <p className="mt-2 text-sm text-muted pl-8">{request.notes}</p>
                  )}
                  {request.admin_notes && (
                    <div className="mt-2 pl-8 text-sm">
                      <span className="text-blue-400">Note: </span>
                      <span className="text-secondary">{request.admin_notes}</span>
                    </div>
                  )}
                  <div className="mt-2 pl-8 text-xs text-muted">
                    {t('supply.requested')} {format(new Date(request.created_at), 'dd.MM.yyyy')}
                  </div>
                  {/* Action buttons based on status */}
                  <div className="mt-3 flex flex-wrap gap-2 pl-8">
                    {request.status === 'pending' && (
                      <>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'approved')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-500"
                        >
                          <Check className="w-3 h-3" />
                          {t('supply.approve')}
                        </button>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'denied')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-red-600 text-white rounded-lg hover:bg-red-500"
                        >
                          <X className="w-3 h-3" />
                          {t('supply.deny')}
                        </button>
                      </>
                    )}
                    {request.status === 'approved' && (
                      <>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'purchased')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-purple-600 text-white rounded-lg hover:bg-purple-500"
                        >
                          <ShoppingCart className="w-3 h-3" />
                          {t('supply.markPurchased')}
                        </button>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'pending')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted"
                        >
                          <RotateCcw className="w-3 h-3" />
                          {t('supply.backToPending')}
                        </button>
                      </>
                    )}
                    {request.status === 'purchased' && (
                      <>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'delivered')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-green-600 text-white rounded-lg hover:bg-green-500"
                        >
                          <Check className="w-3 h-3" />
                          {t('supply.markDelivered')}
                        </button>
                        <button
                          onClick={() => handleUpdateSupplyStatus(request.id, 'approved')}
                          className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted"
                        >
                          <RotateCcw className="w-3 h-3" />
                          {t('supply.backToApproved')}
                        </button>
                      </>
                    )}
                    {request.status === 'delivered' && (
                      <button
                        onClick={() => handleUpdateSupplyStatus(request.id, 'purchased')}
                        className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted"
                      >
                        <RotateCcw className="w-3 h-3" />
                        {t('supply.backToPurchased')}
                      </button>
                    )}
                    {request.status === 'denied' && (
                      <button
                        onClick={() => handleUpdateSupplyStatus(request.id, 'pending')}
                        className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted"
                      >
                        <RotateCcw className="w-3 h-3" />
                        {t('supply.reopen')}
                      </button>
                    )}
                    {/* Edit and delete - available for all statuses */}
                    <button
                      onClick={() => startEditSupplyRequest(request)}
                      className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted"
                    >
                      <Edit className="w-3 h-3" />
                      Edit
                    </button>
                    <button
                      onClick={() => handleDeleteSupplyRequest(request.id)}
                      className="flex items-center gap-1 px-3 py-1.5 text-sm bg-surface-hover rounded-lg hover:bg-surface-muted text-red-400"
                    >
                      <Trash2 className="w-3 h-3" />
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-12 text-muted bg-surface rounded-lg">
              <ShoppingCart className="w-12 h-12 mx-auto mb-4 opacity-50" />
              <p>{t('supply.noRequests')} {selectedWorker.name}</p>
              <button
                onClick={() => setShowSupplyModal(true)}
                className="mt-4 px-4 py-2 bg-farm-green text-white rounded-lg hover:bg-farm-green-light"
              >
                {t('supply.requestFirst')}
              </button>
            </div>
          )}
          </>
          )}
        </div>
      ) : workers.length === 0 ? (
        <div className="text-center py-12 rounded-lg" style={{ backgroundColor: 'var(--color-bg-surface)', color: 'var(--color-text-muted)' }}>
          <User className="w-12 h-12 mx-auto mb-4" style={{ color: 'var(--color-text-muted)', opacity: 0.5 }} />
          <p>No workers yet. Add one to get started!</p>
          <button
            onClick={() => { setShowAddWorker(true); setEditingWorker(null); resetWorkerForm(); }}
            className="mt-4 px-4 py-2 bg-farm-green text-white rounded-lg hover:bg-farm-green-light"
          >
            Add Your First Worker
          </button>
        </div>
      ) : (
        <div className="text-center py-12 text-muted bg-surface rounded-lg">
          <p>{t('selectWorker')}</p>
        </div>
      )}

      {/* Add/Edit Worker Modal */}
      {showAddWorker && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-md max-h-[90vh] overflow-y-auto">
            <h2 className="text-xl font-bold mb-4">
              {editingWorker ? t('worker.editWorker') : t('worker.addWorker')}
            </h2>
            <form onSubmit={handleAddWorker} className="space-y-4">
              <div>
                <label className="block text-sm text-muted mb-1">{t('worker.name')}</label>
                <input
                  type="text"
                  value={workerFormData.name}
                  onChange={(e) => setWorkerFormData({ ...workerFormData, name: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  placeholder={t('worker.namePlaceholder')}
                  required
                />
              </div>
              <div>
                <label className="block text-sm text-muted mb-1">{t('worker.role')}</label>
                <input
                  type="text"
                  value={workerFormData.role}
                  onChange={(e) => setWorkerFormData({ ...workerFormData, role: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  placeholder={t('worker.rolePlaceholder')}
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm text-muted mb-1">{t('worker.phone')}</label>
                  <input
                    type="tel"
                    value={workerFormData.phone}
                    onChange={(e) => setWorkerFormData({ ...workerFormData, phone: formatPhoneNumber(e.target.value) })}
                    placeholder="(000)000-0000"
                    className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  />
                </div>
                <div>
                  <label className="block text-sm text-muted mb-1">{t('worker.email')}</label>
                  <input
                    type="email"
                    value={workerFormData.email}
                    onChange={(e) => setWorkerFormData({ ...workerFormData, email: e.target.value })}
                    className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm text-muted mb-1">{t('worker.notes')}</label>
                <textarea
                  value={workerFormData.notes}
                  onChange={(e) => setWorkerFormData({ ...workerFormData, notes: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  rows={2}
                  placeholder={t('worker.notesPlaceholder')}
                />
              </div>
              <div>
                <label className="block text-sm text-muted mb-1">{t('worker.language')}</label>
                <select
                  value={workerFormData.language}
                  onChange={(e) => setWorkerFormData({ ...workerFormData, language: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                >
                  <option value="en">English</option>
                  <option value="es">Español (Spanish)</option>
                </select>
                <p className="text-xs text-muted mt-1">{t('worker.languageHint')}</p>
              </div>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => { setShowAddWorker(false); setEditingWorker(null); }}
                  className="flex-1 px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
                >
                  {t('modal.cancel')}
                </button>
                <button
                  type="submit"
                  className="flex-1 px-4 py-2 bg-farm-green text-white rounded-lg hover:bg-farm-green-light"
                >
                  {editingWorker ? t('worker.update') : t('worker.add')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Event Modal for creating/editing tasks */}
      {showEventModal && selectedWorker && (
        <EventModal
          event={editingTask}
          defaultDate={new Date()}
          defaultWorkerId={selectedWorker.id}
          forWorkerTask={true}
          onClose={() => { setShowEventModal(false); setEditingTask(null); }}
          onSaved={handleTaskSaved}
        />
      )}

      {/* Complete Task Modal */}
      {completeModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-md">
            <h2 className="text-xl font-bold mb-4">{t('modal.completeTask')}</h2>
            <p className="text-secondary mb-4">{completeModal.title}</p>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-muted mb-1">{t('modal.completionNoteOptional')}</label>
                <textarea
                  value={completeNote}
                  onChange={(e) => setCompleteNote(e.target.value)}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  rows={2}
                  placeholder={t('modal.completionNotePlaceholder')}
                />
              </div>
              <div className="flex gap-3">
                <button
                  onClick={() => { setCompleteModal(null); setCompleteNote(''); }}
                  className="flex-1 px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
                >
                  {t('modal.cancel')}
                </button>
                <button
                  onClick={handleCompleteTask}
                  className="flex-1 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-500"
                >
                  {t('task.complete')}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Block Task Modal */}
      {blockModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-md">
            <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
              <AlertCircle className="w-6 h-6 text-orange-400" />
              {t('modal.cannotCompleteTask')}
            </h2>
            <p className="text-secondary mb-4">{blockModal.title}</p>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-muted mb-1">{t('modal.reasonRequired')}</label>
                <textarea
                  value={blockReason}
                  onChange={(e) => setBlockReason(e.target.value)}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  rows={3}
                  placeholder={t('modal.reasonPlaceholder')}
                  required
                />
              </div>
              <div className="flex gap-3">
                <button
                  onClick={() => { setBlockModal(null); setBlockReason(''); }}
                  className="flex-1 px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
                >
                  {t('modal.cancel')}
                </button>
                <button
                  onClick={handleBlockTask}
                  disabled={!blockReason.trim()}
                  className="flex-1 px-4 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-500 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {t('modal.markBlocked')}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Assign Existing Task Modal */}
      {showAssignModal && selectedWorker && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-lg max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-bold">
                Assign Task to {selectedWorker.name}
              </h2>
              <button
                onClick={() => setShowAssignModal(false)}
                className="p-1 text-muted hover:text-white"
              >
                <X className="w-6 h-6" />
              </button>
            </div>
            <p className="text-sm text-muted mb-4">
              Select an existing task to assign to this worker. Assigned tasks will only appear here and won't show on the dashboard or calendar.
            </p>
            <div className="flex-1 overflow-y-auto">
              {assignableLoading ? (
                <div className="flex justify-center py-8">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-farm-green"></div>
                </div>
              ) : assignableTasks.length > 0 ? (
                <div className="space-y-2">
                  {assignableTasks.map(task => (
                    <div
                      key={task.id}
                      className="flex items-center justify-between bg-surface-soft rounded-lg p-3 hover:bg-surface-hover"
                    >
                      <div className="flex-1 min-w-0">
                        <div className="font-medium truncate">{task.title}</div>
                        <div className="flex items-center gap-2 text-sm text-muted">
                          {task.due_date && <span>{new Date(task.due_date + 'T00:00:00').toLocaleDateString('de-DE', { month: '2-digit', day: '2-digit', year: 'numeric' })}</span>}
                          {task.category && <span className="px-2 py-0.5 bg-surface-hover rounded text-xs">{task.category}</span>}
                          {task.task_type && <span className="px-2 py-0.5 bg-blue-600/30 rounded text-xs">{task.task_type}</span>}
                        </div>
                      </div>
                      <button
                        onClick={() => handleAssignTask(task.id)}
                        className="ml-3 px-3 py-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-500 text-sm flex items-center gap-1"
                      >
                        <Plus className="w-4 h-4" />
                        Assign
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-8 text-muted">
                  <ClipboardList className="w-12 h-12 mx-auto mb-4 opacity-50" />
                  <p>No unassigned tasks available</p>
                  <p className="text-sm mt-2">Create a new task or unassign one from another worker</p>
                </div>
              )}
            </div>
            <div className="mt-4 pt-4 border-t border-subtle">
              <button
                onClick={() => setShowAssignModal(false)}
                className="w-full px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Supply Request Modal (Create or Edit) */}
      {showSupplyModal && selectedWorker && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-md">
            <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
              <ShoppingCart className="w-6 h-6 text-farm-green" />
              {editingSupplyRequest ? t('supply.editRequest') : t('supply.requestSupply')}
            </h2>
            <form onSubmit={editingSupplyRequest ? handleEditSupplyRequest : handleAddSupplyRequest} className="space-y-4">
              <div>
                <label className="block text-sm text-muted mb-1">{t('supply.itemNeeded')}</label>
                <input
                  type="text"
                  value={supplyFormData.item_name}
                  onChange={(e) => setSupplyFormData({ ...supplyFormData, item_name: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  placeholder={t('supply.itemPlaceholder')}
                  required
                />
              </div>
              <div>
                <label className="block text-sm text-muted mb-1">{t('supply.quantity')}</label>
                <input
                  type="number"
                  min="1"
                  value={supplyFormData.quantity}
                  onChange={(e) => setSupplyFormData({ ...supplyFormData, quantity: parseInt(e.target.value) || 1 })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                />
              </div>
              <div>
                <label className="block text-sm text-muted mb-1">{t('supply.notesOptional')}</label>
                <textarea
                  value={supplyFormData.notes}
                  onChange={(e) => setSupplyFormData({ ...supplyFormData, notes: e.target.value })}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  rows={2}
                  placeholder={t('supply.notesPlaceholder')}
                />
              </div>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => { setShowSupplyModal(false); setEditingSupplyRequest(null); setSupplyFormData({ item_name: '', quantity: 1, notes: '' }); }}
                  className="flex-1 px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
                >
                  {t('modal.cancel')}
                </button>
                <button
                  type="submit"
                  className="flex-1 px-4 py-2 bg-farm-green text-white rounded-lg hover:bg-farm-green-light"
                >
                  {editingSupplyRequest ? t('supply.saveChanges') : t('supply.submitRequest')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Worker Note Modal */}
      {noteModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-surface rounded-lg p-6 w-full max-w-md">
            <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
              <StickyNote className="w-6 h-6 text-purple-400" />
              {noteModal.worker_note ? 'Edit Note' : 'Add Note'}
            </h2>
            <p className="text-secondary mb-4">{noteModal.title}</p>
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-muted mb-1">Your Note</label>
                <textarea
                  value={workerNoteText}
                  onChange={(e) => setWorkerNoteText(e.target.value)}
                  className="w-full bg-surface-soft rounded-lg px-4 py-2"
                  rows={4}
                  placeholder="e.g., Started cleaning, waiting for supplies, needs follow-up..."
                />
              </div>
              <div className="flex gap-3">
                <button
                  onClick={() => { setNoteModal(null); setWorkerNoteText(''); }}
                  className="flex-1 px-4 py-2 bg-surface-hover rounded-lg hover:bg-surface-muted"
                >
                  Cancel
                </button>
                <button
                  onClick={handleSaveNote}
                  className="flex-1 px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-500"
                >
                  Save Note
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default WorkerTasks
