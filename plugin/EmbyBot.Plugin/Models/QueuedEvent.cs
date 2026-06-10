namespace EmbyBot.Plugin.Models;

public sealed record QueuedEvent(
    string EventId,
    EmbyBotEvent Payload,
    bool Important = false
);
