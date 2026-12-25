import type { AndroidStorageState } from '@/api/client'
export type ThemeMode = 'system' | 'dark' | 'light'
export type Palette =
  'classic' | 'teal' | 'sarcelle' | 'indigo' | 'lavender' | 'ember' | 'amoled' | 'anikku'
export interface AppPreferences {
  onboardingCompleted: boolean
  theme: ThemeMode | null
  palette: Palette | null
  checkUpdates: boolean
  updateChannel: 'stable' | 'beta'
  lastSeenVersion?: string | null
  cpuAllocationPercent?: number
  hardwareAcceleration?: boolean
  longPressLibrary?: boolean
}
export interface StartupSnapshot {
  preferences: AppPreferences
  currentVersion: string
  runtime: 'android' | 'desktop' | 'web'
  androidFlavor?: 'full' | 'standard' | 'core' | null
  coreEdition?: boolean
  os: string
  architecture: string
  cpuCores?: number
  storageEditable: boolean
  native: AndroidStorageState | null
  downloadDirectory: string
}
export interface ReleaseAsset {
  name: string
  label: string
  url: string
  size: number | null
}
export interface AppRelease {
  version: string
  notes: string
  url: string
  assets: ReleaseAsset[]
}
export interface UpdateCheck {
  status: 'available' | 'current' | 'offline' | 'empty'
  currentVersion: string
  channel: 'stable' | 'beta'
  release: AppRelease | null
}
export interface UpdateInstallStatus {
  state:
    | 'idle'
    | 'downloading'
    | 'verifying'
    | 'installing'
    | 'permission_required'
    | 'waiting_user'
    | 'ready'
    | 'completed'
    | 'cancelled'
    | 'failed'
  version: string | null
  assetName: string | null
  targetFlavor?: 'full' | 'standard' | 'core' | null
  downloadedBytes: number
  totalBytes: number
  percent: number
  filePath: string | null
  exportedPath?: string | null
  manualInstallRequired?: boolean
  installDir: string | null
  executablePath: string | null
  operationId?: string | null
  restartRequired: boolean
  message: string | null
  error: string | null
}
