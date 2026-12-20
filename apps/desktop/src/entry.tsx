import { createRoot } from 'react-dom/client';
import Workbench from './main';
import { isWeb } from './transport';
import WebEntry from './web_entry';

createRoot(document.getElementById('root')!).render(isWeb ? <WebEntry /> : <Workbench />);
