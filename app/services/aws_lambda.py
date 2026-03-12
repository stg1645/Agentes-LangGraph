"""
Servicio AWS Lambda para ejecución de funciones serverless.

Este servicio encapsula todas las operaciones con Lambda:
- Invocación síncrona (RequestResponse)
- Invocación asíncrona (Event - fuego y olvido)
- Manejo automático de codificación/decodificación de payloads

Las credenciales se obtienen de variables de entorno o del rol IAM del contenedor.
"""

import os
import json
from typing import Optional, Any, Dict
import boto3
from botocore.exceptions import ClientError, BotoCoreError

# Configuración desde variables de entorno
LAMBDA_REGION = os.getenv("AWS_REGION", "us-east-1")
LAMBDA_ENDPOINT_URL = os.getenv("LAMBDA_ENDPOINT_URL")  # Para LocalStack o endpoints alternativos

# Cliente Lambda (singleton)
_lambda_client = None


def _get_lambda_client():
    """
    Obtiene o crea el cliente Lambda de forma lazy.

    Las credenciales se inyectan automáticamente desde:
    - Variables de entorno (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY)
    - Rol IAM (cuando corre en ECS/EKS)
    - Archivo ~/.aws/credentials (desarrollo local)
    """
    global _lambda_client
    if _lambda_client is None:
        _lambda_client = boto3.client(
            "lambda",
            region_name=LAMBDA_REGION,
            endpoint_url=LAMBDA_ENDPOINT_URL,
        )
    return _lambda_client


class LambdaService:
    """
    Servicio estático para operaciones Lambda.

    Uso:
        from app.services.aws_lambda import LambdaService

        # Invocación síncrona
        result = LambdaService.invoke("mi-funcion", {"key": "value"})

        # Invocación asíncrona (fuego y olvido)
        status = LambdaService.invoke("mi-funcion", {"key": "value"}, sync=False)
    """

    @staticmethod
    def invoke(
        function_name: str,
        payload: Dict[str, Any],
        sync: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Invoca una función Lambda.

        Args:
            function_name: Nombre o ARN de la función Lambda
            payload: Diccionario con los datos a enviar (se serializa a JSON)
            sync: Si True, espera la respuesta (RequestResponse).
                  Si False, fuego y olvido (Event).

        Returns:
            - Si sync=True: Diccionario con la respuesta de la función
            - Si sync=False: Diccionario con {"status_code": 202}

        Raises:
            ValueError: Si falla la invocación
            ClientError: Si hay errores de AWS

        Examples:
            # Síncrono (espera respuesta)
            resultado = LambdaService.invoke(
                "procesar-pago",
                {"monto": 100, "moneda": "USD"}
            )
            print(resultado)  # {"status": "aprobado", "txn_id": "..."}

            # Asíncrono (fuego y olvido)
            respuesta = LambdaService.invoke(
                "enviar-email",
                {"to": "user@example.com", "subject": "Hola"},
                sync=False
            )
            print(respuesta)  # {"status_code": 202}
        """
        try:
            client = _get_lambda_client()

            # Serializar payload a JSON
            payload_json = json.dumps(payload)

            # Determinar tipo de invocación
            invocation_type = "RequestResponse" if sync else "Event"

            # Invocar función
            response = client.invoke(
                FunctionName=function_name,
                InvocationType=invocation_type,
                Payload=payload_json
            )

            # Procesar respuesta según el tipo de invocación
            if sync:
                # Invocación síncrona: leer y decodificar el payload
                status_code = response["StatusCode"]

                if status_code != 200:
                    raise ValueError(
                        f"Lambda retornó status code {status_code}. "
                        f"FunctionError: {response.get('FunctionError', 'N/A')}"
                    )

                # El payload viene como StreamingBody, hay que leerlo
                raw_payload = response["Payload"].read()

                # Decodificar de bytes a string, luego a dict
                payload_str = raw_payload.decode("utf-8")

                # Manejar diferentes formatos de respuesta
                try:
                    # Intentar parsear como JSON directamente
                    result = json.loads(payload_str)

                    # Si Lambda retorna un error dentro del payload
                    if isinstance(result, dict) and result.get("errorType"):
                        raise ValueError(
                            f"Error en ejecución Lambda: {result.get('errorType')} - "
                            f"{result.get('errorMessage')}"
                        )

                    return result

                except json.JSONDecodeError:
                    # Si no es JSON, retornar el string tal cual
                    return {"response": payload_str}

            else:
                # Invocación asíncrona (fuego y olvido)
                status_code = response["StatusCode"]

                if status_code != 202:
                    raise ValueError(
                        f"Invocación asíncrona falló. Status esperado: 202, "
                        f"recibido: {status_code}"
                    )

                return {"status_code": status_code}

        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            error_message = e.response.get("Error", {}).get("Message", str(e))

            # Errores comunes
            if error_code == "ResourceNotFoundException":
                raise ValueError(
                    f"Función Lambda no encontrada: {function_name}"
                )
            elif error_code == "InvalidPayloadContentException":
                raise ValueError(
                    f"Payload inválido para función {function_name}: {error_message}"
                )
            else:
                raise ValueError(
                    f"Error AWS Lambda [{error_code}]: {error_message}"
                )

        except BotoCoreError as e:
            raise ValueError(f"Error de conexión con AWS Lambda: {str(e)}")

        except Exception as e:
            raise ValueError(f"Error inesperado invocando Lambda: {str(e)}")
