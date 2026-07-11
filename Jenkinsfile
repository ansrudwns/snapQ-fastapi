pipeline {
    agent any

    parameters {
        booleanParam(
            name: 'PUSH_TO_ACR',
            defaultValue: false,
            description: 'Historical Azure push step; enable only with active credentials and explicit intent.'
        )
    }
      
    environment {
        APP_NAME = "msai-firstpjt-fastapi-app"
        ACR_NAME = "backprojectacr"
        ACR_LOGIN_SERVER = "backprojectacr.azurecr.io"
    }

    stages {
        stage('Cleanup Workspace') {
            steps {
                cleanWs()
            }
        }

        stage('Checkout Code') {
            steps {
                git branch: 'master', url: 'https://github.com/ansrudwns/snapQ-fastapi.git'
            }
        }

        stage('Build Docker Image') {
            steps {
                script {
                    def IMAGE_TAG = "${env.ACR_LOGIN_SERVER}/${env.APP_NAME}:${env.BUILD_NUMBER}"
                    sh "docker build -t ${IMAGE_TAG} ."
                }
            }
        }

        stage('Login to Azure & Push to ACR') {
            when {
                expression { return params.PUSH_TO_ACR }
            }
            steps {
                withCredentials([
                    string(credentialsId: 'AZURE_APP_ID', variable: 'AZURE_APP_ID'),
                    string(credentialsId: 'AZURE_PASSWORD', variable: 'AZURE_PASSWORD'),
                    string(credentialsId: 'AZURE_TENANT_ID', variable: 'AZURE_TENANT_ID')
                ]) {
                    sh """
                    echo Azure login...
                    az login --service-principal -u $AZURE_APP_ID -p $AZURE_PASSWORD --tenant $AZURE_TENANT_ID

                    echo Logging into ACR...
                    az acr login --name ${env.ACR_NAME}

                    echo Pushing Docker image to ACR...
                    docker push ${env.ACR_LOGIN_SERVER}/${env.APP_NAME}:${env.BUILD_NUMBER}
                    """
                }
            }
        }
    }
}
