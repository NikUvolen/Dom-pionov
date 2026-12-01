export async function notificationToggle(state,enabled,save){if(!state.linked)throw Error('Привяжите Telegram');return await save({enabled});}
