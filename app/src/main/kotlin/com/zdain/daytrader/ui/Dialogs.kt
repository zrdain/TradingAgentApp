package com.zdain.daytrader.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.zdain.daytrader.data.ServerSettings

@Composable
fun ConfirmDialog(
    title: String,
    text: String,
    confirm: String,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = { Text(text) },
        confirmButton = { TextButton(onClick = onConfirm) { Text(confirm) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

@Composable
fun StopDialog(positions: Int, onStop: (flatten: Boolean) -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Stop trading?") },
        text = {
            Text(
                "You have $positions open position${if (positions == 1) "" else "s"}. " +
                    "Stopping without selling leaves them open and unmonitored until you start again.",
            )
        },
        confirmButton = {
            Column(verticalArrangement = Arrangement.spacedBy(0.dp)) {
                TextButton(onClick = { onStop(true) }, modifier = Modifier.fillMaxWidth()) { Text("Sell all & stop") }
                TextButton(onClick = { onStop(false) }, modifier = Modifier.fillMaxWidth()) { Text("Stop, keep positions") }
                TextButton(onClick = onDismiss, modifier = Modifier.fillMaxWidth()) { Text("Cancel") }
            }
        },
    )
}

@Composable
fun SettingsDialog(current: ServerSettings, onSave: (ServerSettings) -> Unit, onDismiss: () -> Unit) {
    var url by remember { mutableStateOf(current.url) }
    var token by remember { mutableStateOf(current.token) }
    var fingerprint by remember { mutableStateOf(current.fingerprint) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Agent server") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Run `python server.py` in robinhood-day-agent and enter the URL, token and certificate fingerprint it prints.")
                OutlinedTextField(
                    value = url,
                    onValueChange = { url = it },
                    label = { Text("URL") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = token,
                    onValueChange = { token = it },
                    label = { Text("Access token") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = fingerprint,
                    onValueChange = { fingerprint = it },
                    label = { Text("Certificate SHA-256") },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        },
        confirmButton = { TextButton(onClick = { onSave(ServerSettings(url.trim(), token.trim(), fingerprint.trim())) }) { Text("Save") } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
