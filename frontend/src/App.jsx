import React, { useState } from 'react';
import SchedulerForm from './components/SchedulerForm';
import ScheduledList from './components/ScheduledList';

function App() {
  const [view, setView] = useState('form'); // 'form' or 'list'
  const [refreshList, setRefreshList] = useState(0);

  const handleScheduleSuccess = () => {
    setRefreshList(prev => prev + 1); // Increment to trigger refresh
    setView('list'); // Switch to list view after successful schedule
  };

  return (
    <div className="min-h-screen bg-gray-100">
      <nav className="bg-indigo-600 p-4 shadow-md">
        <div className="container mx-auto flex justify-between items-center">
          <h1 className="text-white text-2xl font-bold">WhatsApp Scheduler</h1>
          <div>
            <button
              onClick={() => setView('form')}
              className={`px-4 py-2 rounded-md text-white font-medium ${view === 'form' ? 'bg-indigo-700' : 'hover:bg-indigo-500'}`}
            >
              Schedule New
            </button>
            <button
              onClick={() => setView('list')}
              className={`ml-4 px-4 py-2 rounded-md text-white font-medium ${view === 'list' ? 'bg-indigo-700' : 'hover:bg-indigo-500'}`}
            >
              View Schedules
            </button>
          </div>
        </div>
      </nav>

      <main className="container mx-auto py-8 px-4">
        {view === 'form' ? (
          <SchedulerForm onScheduleSuccess={handleScheduleSuccess} />
        ) : (
          <ScheduledList refreshTrigger={refreshList} />
        )}
      </main>
    </div>
  );
}

export default App;
