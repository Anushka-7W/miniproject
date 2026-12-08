import { createContext, useContext } from 'react';

export const AdminContext = createContext({ user: null });
export const useAdmin = () => useContext(AdminContext);