import { create } from 'zustand';

interface DrawerState {
  isOpen: boolean;
  taskId: string | null;
  openDrawer: (taskId: string) => void;
  closeDrawer: () => void;
}

export const useDrawerStore = create<DrawerState>((set) => ({
  isOpen: false,
  taskId: null,
  openDrawer: (taskId: string) => set({ isOpen: true, taskId }),
  closeDrawer: () => set({ isOpen: false, taskId: null }),
}));
